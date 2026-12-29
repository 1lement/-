from ..core import access as access8
from ..core import dispatch as dispatch
import discord as d
import asyncio

layout = {
    "КПП": "вступить-в-клан устав справочник",
    "УВЕДОМЛЕНИЯ": "сборы мейн турниры вайпы",
    "ПОДДЕРЖКА": "тикеты",
    "ПРОГРЕСС": "профиль рейтинг консоль",
    "БУНКЕР": "общение медиа отпуск контракты База Рейд Музыка Создать АФК",
    "ПРИВАТЫ": "",
    "ШТАБ": "управление модерация аналитика обновления",
    "ТИКЕТЫ": "очередь",
    "СОБЕСЕДОВАНИЯ": "",
    "ЛОГИ И АУДИТ": "логи безопасность",
    "ОСНОВНОЙ СОСТАВ": "основной-чат сдача-фарма сейф-кодов",
    "НЕЙРОСЕТЬ": "терминал",
}
staff = ["Лидер", access8.TECH, "Офицер"]
base = staff + ["Рейд-лидер", "Основа", "Рекрут"]
jobs = [
    "Комбатер",
    "Билдер",
    "Электрик / Трубач",
    "Сортировщик",
    "Фермер / Крафтер",
    "Пилот",
]
display = {
    # Public role names. Internal keys stay stable for existing installations.
    "Лидер": "Лидер",
    "Офицер": "CEO Лидер",
    "Рейд-лидер": "Коллер",
    "Комбатер": "Комбат",
    "Пилот": "Пилот",
    "Билдер": "Билдер",
    "Электрик / Трубач": "Электрик",
    "Сортировщик": "Сортировщик",
    "Фармила": "Фермер",
    "Фермер / Крафтер": "Фермер",
    "Основа": "Основа / Мейн стак",
    "Рекрут": "Рекрут",
    "Гость": "Гость / Кандидат",
}


def title_role(k):
    return "◆ 〡 " + display.get(k, k)


icons = {
    "КПП": "🚧",
    "УВЕДОМЛЕНИЯ": "📡",
    "ШТАБ": "⚙",
    "ПРОГРЕСС": "📈",
    "БУНКЕР": "☢",
    "ПРИВАТЫ": "🔐",
    "ПОДДЕРЖКА": "🛟",
    "ЛОГИ И АУДИТ": "📜",
    "ОСНОВНОЙ СОСТАВ": "🛡",
    "НЕЙРОСЕТЬ": "🧠",
    "ТИКЕТЫ": "🎫",
    "СОБЕСЕДОВАНИЯ": "🎙",
}


def category_name(n, k):
    return f"{n + (n > 1):02}  {icons.get(k, '◆')} ━━━ {k}"


def channel_name(k):
    icon = {
        "вступить-в-клан": "📩",
        "устав": "📜",
        "справочник": "📚",
        "сборы": "📢",
        "турниры": "🏆",
        "управление": "🎛",
        "обновления": "📣",
        "модерация": "🛡",
        "логи": "📋",
        "безопасность": "🔒",
        "профиль": "👤",
        "консоль": "💻",
        "рейтинг": "🥇",
        "статистика": "📊",
        "общение": "💬",
        "Создать": "➕",
        "медиа": "📷",
        "АФК": "💤",
        "контракты": "📑",
        "сейф-кодов": "🔐",
        "отпуск": "🌴",
        "очередь": "📥",
        "тикеты": "🎫",
    }.get(k, "🔊" if k[0].isupper() else "◆")
    return k if k == "мейн" else icon + "・" + k


def audience(cat, key):
    if cat == "ОСНОВНОЙ СОСТАВ":
        return staff + ["Основа", "Рейд-лидер"]
    if cat in ("ШТАБ", "ТИКЕТЫ", "СОБЕСЕДОВАНИЯ", "ЛОГИ И АУДИТ"):
        return staff
    if cat == "УВЕДОМЛЕНИЯ" or key in (
        "тикеты",
        "сборы",
        "общение",
        "медиа",
        "консоль",
        "вступить-в-клан",
        "устав",
    ):
        return base
    return base[:-1]


def channel_permissions(g, s, category, name, chat):
    ow = rights(
        g,
        s,
        audience(category, name),
        category == "ПОДДЕРЖКА" or name in ("вступить-в-клан", "устав", "консоль"),
        chat,
    )
    guest = g.get_role(s["roles"].get("Гость", 0))
    if (
        guest
        and category != "ПОДДЕРЖКА"
        and name not in ("вступить-в-клан", "устав", "тикеты")
    ):
        ow[guest] = d.PermissionOverwrite(view_channel=False)
    for rid in access8.role_ids(s,"Рейд-лидер"):
        raid = g.get_role(rid)
        if raid and raid in ow and name in ("Рейд", "сборы"):
            ow[raid].priority_speaker = True
            ow[raid].mention_everyone = True
            ow[raid].send_messages = True
    return ow


def role_perms(k):
    if k == "Лидер":
        return d.Permissions(administrator=True, priority_speaker=True)
    if k == access8.TECH:
        return d.Permissions(
            manage_channels=True,
            manage_messages=True,
            manage_webhooks=True,
            view_audit_log=True,
        )
    if k == "Офицер":
        return d.Permissions(manage_messages=True, mute_members=True, move_members=True)
    return d.Permissions.none()


def admin(m):
    return access8.leader(m) or access8.technician(access8.state or {}, m)


def has(s, m, roles):
    return not m.bot and (
        access8.leader(m, s)
        or ("Офицер" in roles and access8.external(s, m))
        or access8.matches(s,m,roles)
    )


def channel(g, s, name):
    return g.get_channel(s["channels"].get(name, 0))


def rights(g, s, roles, public=False, chat=False):
    ow = {
        g.default_role: d.PermissionOverwrite(
            view_channel=public,
            send_messages=chat if public else False,
            read_message_history=True,
        ),
        g.me: d.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            attach_files=True,
            read_message_history=True,
            connect=True,
            speak=True,
            manage_channels=True,
            manage_roles=True,
        ),
    }
    if "Офицер" in roles:
        for uid in access8.external_ids(s):
            role = g.get_role(uid)
            if role:
                ow[role] = d.PermissionOverwrite(
                    view_channel=True,
                    send_messages=chat,
                    connect=True,
                    speak=True,
                    read_message_history=True,
                )
    for rid in access8.all_ids(s,roles):
        r = g.get_role(rid)
        if r and not getattr(r,"managed",False):
            ow[r] = d.PermissionOverwrite(
                view_channel=True,
                send_messages=chat,
                connect=True,
                speak=True,
                attach_files=chat,
                send_messages_in_threads=chat,
            )
    return ow


async def setup(g, db, *, selected=None):
    s = db.s
    safe = selected is not None
    if s.get('safe_install') and not safe:
        raise ValueError('Для защищённой структуры используйте /setup.')
    if safe:
        from bunker_installation import structure
        if "guests" in selected and not g.get_role(s["roles"].get("Гость",0)):
            raise ValueError("Сначала привяжите гостевую роль.")
        chosen = structure(layout, selected)
    else:
        chosen = layout
    if not safe and "COMMUNITY" not in g.features:
        raise ValueError("Включите сообщество в настройках Discord для форума.")
    from bunker_installation import missing_creation_permissions
    missing = missing_creation_permissions(g.me.guild_permissions,selected) if safe else ([] if g.me.guild_permissions.administrator else ['administrator'])
    if missing:
        raise ValueError(
            "Не хватает прав для установки: " + ", ".join(missing)
        )
    if s["guild"] not in (0, g.id):
        raise ValueError("Эта база уже привязана к другому серверу.")
    s["guild"] = g.id
    db.save()
    role_plan = [] if safe else base + jobs
    for k in role_plan:
        if not g.get_role(s["roles"].get(k, 0)):
            r = await dispatch.send(
                g.create_role,
                name=title_role(k),
                colour=d.Colour(
                    {
                        access8.TECH: 0x00C8FF,
                        "Лидер": 0xF16632,
                        "Офицер": 0xE3AA42,
                        "Основа": 0x329D93,
                        "Рекрут": 0x639BEA,
                        "AFK": 0x777777,
                    }.get(k, 0x82919C)
                ),
                permissions=d.Permissions.none() if safe and k == 'Лидер' else role_perms(k),
            )
            s["roles"][k] = r.id
            db.save()
            for _ in range(30):
                if g.get_role(r.id):
                    break
                await asyncio.sleep(0.2)
            if not g.get_role(r.id):
                raise ValueError("Роль ещё не видна. Повторите /setup.")
    for i, (category, items) in enumerate(layout.items(), 1):
        if category not in chosen:
            continue
        items = chosen[category]
        public = i in (1, 3)
        roles = (
            staff + ["Основа"]
            if category == "ОСНОВНОЙ СОСТАВ"
            else staff
            if i >= 7 and category != "НЕЙРОСЕТЬ"
            else base
        )
        cat = g.get_channel(s["cats"].get(category, 0))
        if not cat:
            cat = await dispatch.send(
                g.create_category,
                category_name(i, category),
                overwrites=channel_permissions(g, s, category, None, False),
            )
            s["cats"][category] = cat.id
            s.setdefault("owned04",{})[str(cat.id)]=["cats",category]
            track_access(s,cat,category,None,False,channel_permissions(g,s,category,None,False),g)
            db.save()
        if not safe and i > 1 and cat.name == f"{i:02} ━━━ {category}":
            await cat.edit(name=f"{i + 1:02} ━━━ {category}")
        for name in items.split():
            if name=="обновления" and not safe: continue
            if channel(g, s, name):
                continue
            voice = name[0].isupper()
            forum = name == "справочник"
            if safe and forum and 'COMMUNITY' not in g.features:
                continue  # Do not change guild features to create a forum.
            opts = dict(
                category=cat,
                overwrites=channel_permissions(
                    g,
                    s,
                    category,
                    name,
                    voice
                    or forum
                    or name in ("общение", "медиа", "основной-чат", "сдача-фарма"),
                ),
            )
            if name == "мейн" and not safe:
                existing = next(
                    (x for x in g.text_channels if x.name.split("・")[-1] == "мейн"),
                    None,
                )
                if existing:
                    s["channels"][name] = existing.id
                    db.save()
                    continue
            if forum:
                c = await dispatch.send(
                    g.create_forum,
                    channel_name(name),
                    available_tags=[
                        d.ForumTag(name=x)
                        for x in [
                            "Стройка",
                            "Рейды",
                            "Ферма",
                            "Электрика",
                            "PvP",
                            "Бот",
                            "Вопрос",
                        ]
                    ],
                    **opts,
                )
            elif voice:
                c = await dispatch.send(
                    g.create_voice_channel, channel_name(name), **opts
                )
            else:
                c = await dispatch.send(
                    g.create_text_channel, channel_name(name), **opts
                )
            s["channels"][name] = c.id
            s.setdefault("owned04",{})[str(c.id)]=["channels",name]
            track_access(s,c,category,name,voice or forum or name in ("общение","медиа","основной-чат","сдача-фарма"),opts["overwrites"],g)
            db.save()

    from ..cogs.guests import setup_zone

    if not safe or 'guests' in selected:
        await setup_zone(g, db, isolate_existing=not safe)


def role_overwrites(g, overwrites):
    return {str(role.id):[v.value for v in policy.pair()] for role,policy in overwrites.items()
            if role != g.default_role and role != g.me and g.get_role(role.id)}


def track_access(s, channel, category, name, chat, overwrites, g):
    # Called only directly after creation. Existing bindings never establish ownership.
    s.setdefault("managed_access",{})[str(channel.id)] = dict(
        category=category, name=name, chat=chat, applied=role_overwrites(g,overwrites))


async def sync_access(b,g):
    s=b.s
    if g.id != s.get("guild") or b.busy or getattr(g,"unavailable",False):
        return
    changed=False
    warnings=[]
    revision=s.get("rev8",0)
    remaining=20
    for cid,row in list(s.get("managed_access",{}).items()):
        group,key=("channels",row["name"]) if row["name"] else ("cats",row["category"])
        if s.get(group,{}).get(key)!=int(cid):
            continue
        channel=g.get_channel(int(cid))
        if not channel:
            continue
        desired=channel_permissions(g,s,row["category"],row["name"],row["chat"])
        target=role_overwrites(g,desired)
        old=row["applied"]
        for rid in sorted(old.keys() | target.keys(),key=lambda value:value in target):
            if b.busy or s.get("rev8",0)!=revision or not remaining:
                if changed:
                    b.db.save()
                return
            role=g.get_role(int(rid))
            if not role:
                continue
            actual=channel.overwrites_for(role)
            previous=old.get(rid,[0,0])
            current=[x.value for x in actual.pair()]
            if current!=previous:
                # Show what changed rather than a repeated opaque role ID.
                labels={"view_channel":"Просмотр канала","send_messages":"Отправка сообщений",
                        "connect":"Подключение","speak":"Говорить","manage_channels":"Управление каналами",
                        "manage_roles":"Управление ролями","read_message_history":"История сообщений",
                        "attach_files":"Вложения","embed_links":"Встроенные ссылки"}
                before=d.PermissionOverwrite.from_pair(d.Permissions(previous[0]),d.Permissions(previous[1]))
                after=d.PermissionOverwrite.from_pair(d.Permissions(current[0]),d.Permissions(current[1]))
                names={None:"наследуется",True:"разрешено",False:"запрещено"}
                diffs=[f"{labels.get(n,n)}: {names[v]} → {names[getattr(after,n)]}"
                       for n,v in before if v!=getattr(after,n)]
                warnings.append(f"{key} · {role.name} ({rid}) · права изменены вручную: "+", ".join(diffs))
                continue
            if old.get(rid)==target.get(rid):
                continue
            if not channel.permissions_for(g.me).manage_roles:
                warnings.append(f"{key} · нет права управлять ролями")
                continue
            remaining-=1
            try:
                await channel.set_permissions(role,overwrite=desired.get(role),reason="BUNKER • обновление привязок")
            except d.HTTPException:
                warnings.append(f"{key} · роль {rid} · Discord отклонил изменение")
                continue
            if rid in target:
                old[rid]=target[rid]
            else:
                old.pop(rid,None)
            changed=True
    if changed or s.get("access_warnings",[])!=warnings:
        s["access_warnings"]=warnings
        b.db.save()


def panel(title, body, kind="info"):
    from .health import COLORS, ICONS

    item = d.Embed(
        title=f"{ICONS[kind]} {title}"[:125],
        description=str(body)[:2000],
        color=COLORS[kind],
    )
    item.set_footer(text="БУНКЕР  •  /guide  ·  /status")
    return item


def success(text):
    return panel("Готово", text, "ok")


def warning(text):
    return panel("Внимание", text, "warn")


def error_with_solution(reason, solution):
    return panel(
        "Действие не завершено",
        f"**1. Что произошло**\n{reason}\n**2. Как исправить**\n{solution}",
        "error",
    )


def leader_panel(body):
    return panel("Панель Лидера", body)
