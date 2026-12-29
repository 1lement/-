from ..core import window as private_window
import render_budget
"""Guild-local tickets. Only the bot writes to the internal review channels."""

import asyncio, time, io, logging, secrets, re
from datetime import datetime
import discord as d
from ..core import access as ac, layout, health, dispatch
from ..core.engine import MSK

types = {
    "anon": "🕵️ Анонимная жалоба",
    "report": "⚖️ Жалоба на игрока",
    "boss": "🛡️ Жалоба на руководство",
    "idea": "💡 Предложение",
    "tech": "🔧 Техническая проблема",
    "appeal": "📋 Обжалование наказания",
    "other": "❓ Другой вопрос",
}
states = [
    "🟡 Ожидает рассмотрения",
    "🔵 Принято в работу",
    "🟠 Решаем проблему",
    "🟣 Ждём ответа автора",
    "🟤 Передано руководству",
    "🟢 Решено",
    "🔴 Отклонено",
    "⚫ Архивировано",
]
colors = (
    0xFFCC46,
    0x459AEF,
    0xFD8836,
    0xB583FA,
    0xB57647,
    0x33D391,
    0xFE5245,
    0x82919C,
)
defaults = [
    "Обращение принято в работу.",
    "Мы занимаемся решением проблемы.",
    "Предоставьте дополнительные доказательства.",
    "Уточните дату и время произошедшего.",
    "Пришлите ссылку на видеозапись или скриншот.",
    "Обращение передано Лидеру.",
    "Нарушение подтверждено. Приняты меры.",
    "Недостаточно доказательств.",
    "Проблема устранена.",
    "Предложение принято на рассмотрение.",
]
gate = asyncio.Lock()
migration = asyncio.Lock()
pending = {}
appointments = {}
now = lambda: int(time.time())
complaints = {"anon", "report", "boss"}


def discord_admin(b, m):
    g = getattr(m, "guild", None)
    return bool(g and g.id == b.s.get("guild") and not m.bot and
                (m.id == g.owner_id or getattr(getattr(m, "guild_permissions", None), "administrator", False)))


def complaint_text(value):
    value = re.sub(r"https?://\S+", " ", str(value)).casefold().strip()
    words = re.findall(r"[^\W\d_]+", value)
    letters = "".join(words)
    return (len(letters) >= 8 and len(set(letters)) >= 5
            and sum(len(w) >= 2 for w in words) >= 2
            and not re.search(r"(.)\1{5,}", letters)
            and not (len(words) >= 3 and len(set(words)) < 2)
            and not all(w in {"test", "тест", "asdf", "qwerty", "фыва", "йцукен"} for w in words))


def complaint_wait(b, own):
    pause = max(1, min(1440, int(b.s.get("support_complaint_cooldown", 15)))) * 60
    return max(0, max((z["created"] + pause - now() for z in own if z["kind"] in complaints), default=0))


def tickets(b):
    return b.s.setdefault("support_cases", {})


def has_pending(s):
    return any(z.get("dirty") or z.get("state",7)<7 for z in s.get("support_cases",{}).values())


def staff(b, m):
    return ac.level(b.s, m) >= 2 or (
        bool(b.s.get("support_raid")) and ac.raid_lead(b.s, m)
    )


def allowed(b, m, z):
    if not m or not staff(b, m) or m.id in (z["author"], z.get("target")):
        return False
    if z.get("owner_only"):
        return m.id == m.guild.owner_id or m.id == b.s.get("support_delegate")
    if z["kind"] == "boss" or z.get("escalated") or z["state"] == 4:
        return ac.privileged(b.s,m) or (
            m.id == b.s.get("support_delegate") and z["author"] == m.guild.owner_id
        )
    return True


def options(view, key, placeholder, items, row=1):
    if items:
        view.add_item(
            d.ui.Select(
                placeholder=placeholder,
                custom_id="b7:support." + key,
                row=row,
                options=[
                    d.SelectOption(label=str(v)[:99], value=str(k)) for k, v in items
                ][:25],
            )
        )
    return view


def panel(b, g):
    rows = list(tickets(b).values())
    answered = [z["first"] - z["created"] for z in rows if z.get("first")]
    avg = f"{sum(answered) // len(answered) // 60} мин" if answered else "нет данных"
    online = (
        sum(
            not m.bot and staff(b, m) and m.status != d.Status.offline
            for m in g.members
        )
        if getattr(getattr(b.bot, "intents", None), "presences", False)
        else None
    )
    return (
        "тикеты",
        (
            6,
            "ЦЕНТР ПОДДЕРЖКИ",
            [
                "Приём обращений открыт"
                if ac.enabled(b.s, "tickets")
                else "Приём временно закрыт",
                f"В работе  {sum(z['state'] < 5 for z in rows)}   /   Первый ответ  {avg}",
                f"Сотрудников онлайн  {online}"
                if online is not None
                else "Ответы в ЛС и в «Мои обращения»",
                "Не публикуйте пароли и коды базы",
            ],
        ),
        [
            "support.create|Тип обращения",
            "support.mine|Мои обращения",
            "support.history|История",
            "support.rules|Правила поддержки",
        ],
    )


def analytics(b, days):
    rows = [z for z in tickets(b).values() if z["created"] >= now() - days * 86400]

    def mean(vals, unit):
        return f"{sum(vals) / len(vals):.1f} {unit}" if vals else "нет данных"

    timers = b.s.get("support_times", [15, 30, 60, 1440])
    report = [
        f"**Поддержка • за {days} дн.**",
        f"Обращений {len(rows)} • решено {sum(z.get('outcome') == 5 for z in rows)}",
        "Первый ответ • "
        + mean(
            [(z["first"] - z["created"]) / 60 for z in rows if z.get("first")], "мин"
        ),
        "Решение • "
        + mean(
            [
                (z["resolved"] - z["created"]) / 60
                for z in rows
                if z.get("outcome") == 5
            ],
            "мин",
        ),
        f"Просрочено {sum(z['state'] < 3 and now() - z['changed'] >= timers[2] * 60 for z in rows)} • повторно открыто {sum(z.get('reopens', 0) for z in rows)}",
    ]
    for actor in sorted({z.get("agent", 0) for z in rows} - {0}):
        own = [z for z in rows if z.get("agent") == actor]
        report.append(
            f"<@{actor}> • {len(own)} обращ. • "
            + mean([z["score"] for z in own if z.get("score")], "★")
        )
    return "\n".join(report)[:1900]


async def migrate(b, g):
    async with migration:
        s = b.s
        if s.get('safe_install') or not s.get("ready") or s.get("guild") != g.id:
            return
        role = g.get_role(s["roles"].get(ac.TECH, 0))
        if not role:
            role = await dispatch.send(
                g.create_role,
                name=layout.title_role(ac.TECH),
                colour=d.Colour(0x00C8FF),
                permissions=layout.role_perms(ac.TECH),
                reason="БУНКЕР • техническая роль без назначения",
            )
            s["roles"][ac.TECH] = role.id
            b.db.save()
            leader = g.get_role(s["roles"].get("Лидер", 0))
            if leader and leader.position > 1 and g.me.top_role > leader:
                await role.edit(
                    position=leader.position - 1, reason="БУНКЕР • техническая роль"
                )
        if role == g.default_role:
            raise ValueError("Проверьте привязку технической роли в /settings.")
        cat = g.get_channel(s["cats"].get("ТИКЕТЫ", 0))
        if cat and not b.chan(g, "очередь"):
            ch = await dispatch.send(
                g.create_text_channel,
                layout.channel_name("очередь"),
                category=cat,
                overwrites=layout.channel_permissions(g, s, "ТИКЕТЫ", "очередь", False),
                reason="БУНКЕР • очередь обращений",
            )
            s["channels"]["очередь"] = ch.id
            b.db.save()
        keys = [
            "очередь",
            "тикеты",
            "сборы",
            "турниры",
            "мейн",
            "управление",
            "логи",
            "аналитика",
            "модерация",
            "безопасность",
        ]
        refs = (
            [role.id]
            + [s["roles"].get(k) for k in layout.base + ["Гость"]]
            + [s["channels"].get(k) for k in keys]
        )
        if s.get("support_applied") == refs:
            return
        for key in keys:
            ch = b.chan(g, key)
            if not ch:
                continue
            if key == "тикеты" and ch.category_id != s["cats"].get("ПОДДЕРЖКА"):
                raise ValueError(
                    "Канал тикетов вне категории ПОДДЕРЖКА. Проверьте /settings перед открытием доступа."
                )
            if key in ("сборы", "турниры", "мейн") and ch.category_id != s["cats"].get(
                "УВЕДОМЛЕНИЯ"
            ):
                continue
            targets = [role]
            if key == "тикеты":
                targets += [g.default_role, g.get_role(s["roles"].get("Гость", 0))]
            if key in ("сборы", "турниры", "мейн", "тикеты"):
                targets += [g.get_role(rid) for rid in ac.all_ids(s,layout.base)]
            for r in set(targets) - {None}:
                ow = ch.overwrites_for(r)
                if (
                    ow.view_channel is True
                    and ow.read_message_history is True
                    and (key != "тикеты" or ow.send_messages is False)
                ):
                    continue
                ow.view_channel = ow.read_message_history = True
                if (
                    key == "тикеты"
                    or r == role
                    or (
                        r.id in ac.role_ids(s,"Рекрут")
                        and key in ("сборы", "турниры", "мейн")
                    )
                ):
                    ow.send_messages = False
                await dispatch.send(
                    ch.set_permissions,
                    r,
                    overwrite=ow,
                    reason="БУНКЕР • доступ к панелям",
                )
        s["support_applied"] = refs
        b.db.save()


def controls(b, num, z):
    path = lambda op: f"support.{op}.{num}"
    if z["state"] >= 5:
        return b.buttons(path("detail") + "|История", path("stateask") + ".7|В архив")
    v = b.buttons(
        path("claim") + "|В работу",
        path("reply") + "|Ответить",
        path("assign") + "|Передать",
        path("detail") + "|История",
        path("stateask") + ".5|Закрыть",
    )
    options(v, f"state.{num}", "Изменить статус", list(enumerate(states)))
    options(
        v,
        f"quick.{num}",
        "Быстрый ответ",
        list(enumerate(b.s.get("support_templates", defaults))),
        2,
    )
    return v


def format_card(num, z, personal=False):
    idx = z["state"]
    kind = z["kind"]
    who = "Скрыт от сотрудников" if kind == "anon" else f"<@{z['author']}>"
    card = d.Embed(
        title=f"{types[kind]}  •  №{num}",
        color=colors[idx],
        description=f"**{states[idx]}**\n\n"
        + d.utils.escape_mentions(z["text"])[:1200],
    )
    if not personal:
        card.add_field(name="Автор", value=who)
        if z.get("target"):
            card.add_field(name="На кого", value=f"<@{z['target']}>")
    if z.get("proof"):
        card.add_field(
            name="Материалы",
            value=d.utils.escape_mentions(z["proof"])[:500],
            inline=False,
        )
    card.add_field(
        name="Приоритет",
        value="Высокий" if kind in ("boss", "report", "anon") else "Обычный",
    )
    card.add_field(
        name="Ответственный",
        value=f"<@{z['agent']}>" if z.get("agent") else "Не назначен",
    )
    card.add_field(name="Создано", value=f"<t:{z['created']}:f>", inline=False)
    last = z["log"][-1]
    card.add_field(
        name="Последнее изменение",
        value=d.utils.escape_mentions(last[2])[:950],
        inline=False,
    )
    card.set_footer(text="БУНКЕР • Поддержка • /support")
    return card


async def graphic(b, num, z):
    idx = z["state"]
    model = (
        [3, 8, 2, 4, 0, 1, 7, 9][idx]
        if idx
        else [3, 6, 2, 4, 0, 1, 7][list(types).index(z["kind"])]
    )
    lines = [
        types[z["kind"]][2:],
        states[idx][2:],
        datetime.fromtimestamp(z["created"], MSK).strftime("%d.%m.%Y  •  %H:%M МСК"),
    ]
    try:
        async with b.draw:
            style = [
                z["kind"],
                "open",
                "work",
                "wait",
                "work",
                "done",
                "reject",
                "archive",
            ][idx]
            return await render_budget.render(
                b.art.render,
                model,
                "ОБРАЩЕНИЕ  /  " + num,
                lines,
                instrument_kind=style,
                winter=True,
            )
    except Exception:
        logging.exception("Графика поддержки")
        return None


def permissions(b, g, z):
    ow = {
        g.default_role: d.PermissionOverwrite(view_channel=False),
        g.me: d.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            attach_files=True,
            manage_webhooks=True,
            read_message_history=True,
        ),
    }
    for m in g.members:
        if allowed(b, m, z):
            ow[m] = d.PermissionOverwrite(
                view_channel=True, read_message_history=True, send_messages=False
            )
    if len(ow) > 98:
        return {k: v for k, v in ow.items() if k in (g.default_role, g.me, g.owner)}
    return ow


async def store_card(b, g, num, z, pic):
    ch = g.get_channel(z.get("channel", 0))
    if z["state"] == 7:
        if (
            ch
            and ch.id == z.get("owned")
            and ch.category_id == b.s["cats"].get("ТИКЕТЫ")
            and ch.topic == "БУНКЕР • Обращение №" + num
        ):
            await ch.delete(reason="БУНКЕР • обращение в архиве")
        z.pop("channel", None)
        return
    ow = permissions(b, g, z)
    if not ch:
        from bunker_installation import active
        if not active(b.s,"tickets") or not ac.enabled(b.s,"tickets"):
            # Existing replies can still reach their author. Do not recreate disabled channels.
            return
        cat = g.get_channel(b.s["cats"].get("ТИКЕТЫ", 0))
        if not cat:
            raise ValueError("Категория ТИКЕТЫ отсутствует. Проверьте /settings.")
        ch = await dispatch.send(
            g.create_text_channel,
            "тикет-" + num,
            category=cat,
            overwrites=ow,
            topic="БУНКЕР • Обращение №" + num,
            reason="БУНКЕР • обращение",
        )
        z.update(channel=ch.id, owned=ch.id, mid=0, panel=0, hook=0)
        b.db.save()
    elif ch.id != z.get("owned") or ch.topic != "БУНКЕР • Обращение №" + num:
        raise ValueError("Изменена привязка тикета. Проверьте его канал.")
    elif ch.overwrites != ow:
        await ch.edit(overwrites=ow, reason="БУНКЕР • обновление доступа")
    card = format_card(num, z)
    if pic:
        card.set_image(url="attachment://support.gif")

    def files():
        return [d.File(io.BytesIO(pic), filename="support.gif")] if pic else []

    hook = None
    if ch.permissions_for(g.me).manage_webhooks and (not z.get("mid") or z.get("hook")):
        try:
            hooks = await ch.webhooks()
            hook = next(
                (
                    x
                    for x in hooks
                    if x.user
                    and x.user.id == g.me.id
                    and x.name == "БУНКЕР • Поддержка"
                    and x.token
                ),
                None,
            )
            if not hook and not z.get("mid"):
                hook = await ch.create_webhook(name="БУНКЕР • Поддержка")
        except d.HTTPException:
            logging.warning("Webhook недоступен для №%s", num)
    if z.get("mid"):
        try:
            if z.get("hook"):
                if not hook or hook.id != z["hook"]:
                    old = await ch.fetch_message(z["mid"])
                    if old.webhook_id == z["hook"]:
                        await old.delete()
                    z["mid"] = 0
                else:
                    try:
                        await hook.edit_message(
                            z["mid"],
                            embed=card,
                            attachments=files(),
                            allowed_mentions=d.AllowedMentions.none(),
                        )
                    except d.Forbidden:
                        old = await ch.fetch_message(z["mid"])
                        if old.webhook_id == z["hook"]:
                            await old.delete()
                        z["mid"] = 0
                        hook = None
            else:
                await ch.get_partial_message(z["mid"]).edit(
                    embed=card, attachments=files()
                )
        except d.NotFound:
            z["mid"] = 0
    if not z.get("mid"):
        if hook:
            try:
                msg = await hook.send(
                    embed=card,
                    files=files(),
                    wait=True,
                    allowed_mentions=d.AllowedMentions.none(),
                )
            except d.HTTPException:
                hook = None
        if not hook:
            msg = await ch.send(
                embed=card, files=files(), allowed_mentions=d.AllowedMentions.none()
            )
        z.update(mid=msg.id, hook=hook.id if hook else 0)
        b.db.save()
    view = controls(b, num, z)
    if z.get("panel"):
        try:
            await ch.get_partial_message(z["panel"]).edit(view=view)
        except d.NotFound:
            z["panel"] = 0
    if not z.get("panel"):
        msg = await ch.send(view=view)
        z["panel"] = msg.id


async def flush(b, g, num, z):
    pic = await graphic(b, num, z)
    if z.get("notify"):
        user = g.get_member(z["author"])
        if user:
            card = format_card(num, z, True)
            kw = {}
            if pic:
                card.set_image(url="attachment://support.gif")
                kw["file"] = d.File(io.BytesIO(pic), filename="support.gif")
            c = b.chan(g, "тикеты")
            if c:
                v = d.ui.View(timeout=None)
                v.add_item(
                    d.ui.Button(
                        label="Мои обращения • /support",
                        url=f"https://discord.com/channels/{g.id}/{c.id}",
                    )
                )
                if z["state"] in (5, 6, 7):
                    v.add_item(
                        d.ui.Button(
                            label="Проблема осталась",
                            custom_id=f"b7:supportdm.{g.id}.reopen.{num}",
                        )
                    )
                    if not z.get("score"):
                        v.add_item(
                            d.ui.Select(
                                placeholder="Оцените поддержку",
                                custom_id=f"b7:supportdm.{g.id}.score.{num}",
                                options=[
                                    d.SelectOption(label="⭐" * n, value=str(n))
                                    for n in range(1, 6)
                                ],
                            )
                        )
                kw["view"] = v
            try:
                await user.send(
                    embed=card, allowed_mentions=d.AllowedMentions.none(), **kw
                )
                z["dm"] = True
            except d.HTTPException:
                z["dm"] = False
        z["notify"] = False
        b.db.save()
    try:
        await store_card(b, g, num, z, pic)
        z["dirty"] = False
    except (d.HTTPException, ValueError):
        logging.exception("Доставка тикета %s", num)
        await health.alert(
            b,
            g,
            "Поддержка",
            "Карточка №" + num + " не обновлена.",
            "Проверьте категорию ТИКЕТЫ, права управления каналами, отправки и вложений. Данные сохранены.",
        )
    b.db.save()


def change(z, state, actor, text, notify=True):
    t = now()
    z.update(
        state=state,
        changed=t,
        dirty=True,
        notify=notify or z.get("notify", False),
        alerts=[],
    )
    if state in (5, 6):
        z.update(resolved=t, outcome=state)
    if state == 7:
        z["archived"] = t
    z["log"].append([t, actor, text])


def form(key, title, *labels):
    modal = d.ui.Modal(title=title, custom_id="b8form:support." + key, timeout=300)
    for label, value, optional in labels:
        modal.add_item(
            d.ui.TextInput(
                label=label,
                style=d.TextStyle.paragraph,
                default=value,
                required=not optional,
                max_length=500,
            )
        )
    return modal


def history(z, page):
    logs = list(reversed(z["log"]))
    rows = logs[page * 3 : page * 3 + 3]
    return "\n\n".join(
        f"<t:{t}:f> • "
        + (f"<@{uid}>" if uid else "Автор")
        + "\n"
        + d.utils.escape_mentions(line)[:500]
        for t, uid, line in rows
    )


def new_case(b, m, kind, x, target=None):
    rows = tickets(b)
    own = [z for z in rows.values() if z["author"] == m.id]
    b.check(
        ac.enabled(b.s, "tickets"),
        "Приём выключен. Обратитесь к Лидеру или проверьте позже.",
    )
    b.check(
        kind in types and x and x[0].strip(), "Нет описания. Напишите, что произошло."
    )
    if kind in complaints:
        b.check(complaint_text(x[0]), "Опишите, что произошло, обычными словами (хотя бы два слова). Цифры, повторения и тестовый текст не принимаются.")
        wait = complaint_wait(b, own)
        b.check(not wait, f"Новая жалоба доступна <t:{now()+wait}:R>. Дополните существующее обращение через /support.")
    b.check(
        not any(z["kind"] == kind and z["state"] < 5 for z in own),
        "Уже есть открытое обращение этого типа. Дополните его в «Мои обращения».",
    )
    b.check(
        sum(z["state"] < 5 for z in own) < 3,
        "Открыто три обращения. Дождитесь решения или дополните одно из них.",
    )
    b.check(
        not any(now() - z["created"] < 30 for z in own),
        "Обращение уже зарегистрировано. Подождите 30 секунд и откройте «Мои обращения».",
    )
    if target:
        b.check(
            not target.bot and target.id != m.id,
            "Выбран бот или ваш аккаунт. Выберите другого участника.",
        )
        if staff(b, target):
            kind = "boss"
    b.check(
        not any(z["kind"] == kind and z["state"] < 5 for z in own),
        "Уже есть обращение этой категории. Откройте «Мои обращения».",
    )
    if kind == "boss":
        b.check(target, "Участник недоступен. Выберите сотрудника повторно.")
    if target and target.id == m.guild.owner_id:
        delegate = m.guild.get_member(b.s.get("support_delegate", 0))
        b.check(
            delegate and delegate.id != m.id and staff(b, delegate),
            "Не назначен независимый сотрудник. Попросите владельца выбрать его в /settings → Поддержка.",
        )
    num = str(b.db.uid())
    z = dict(
        kind=kind,
        author=m.id,
        created=now(),
        text=x[0][:500],
        proof=x[1][:500] if len(x) > 1 else "",
        agent=0,
        log=[],
        target=target.id if target else 0,
        owner_only=bool(kind == "boss" and ac.leader(target, b.s)),
    )
    change(z, 0, 0, "Обращение зарегистрировано")
    rows[num] = z
    b.db.save()
    return num, z


async def appoint(b, i, a, val):
    g = i.guild
    b.check(
        i.user.id == g.owner_id or ac.technician(b.s,i.user),
        "Тех. администраторов назначает владелец или действующий тех. администратор.",
    )
    role = g.get_role(b.s["roles"].get(ac.TECH, 0))
    b.check(
        role and role != g.default_role and role.is_assignable(),
        "Роль недоступна. Поднимите роль бота над технической и проверьте /diag.",
    )
    if a[0] == "tech":
        v = b.buttons()
        v.add_item(
            d.ui.UserSelect(
                custom_id="b7:support.techpick", placeholder="Назначить или снять роль"
            )
        )
        return await private_window.respond(i,
            "Технический администратор получает доступ к настройкам, Steam и резервным копиям. Выберите доверенного сотрудника.",
            ephemeral=True,
            view=v,
        )
    if a[0] == "techpick":
        person = g.get_member(int(val))
        b.check(
            person
            and not person.bot
            and person.id != g.owner_id
            and not ac.leader(person, b.s),
            "Выберите сотрудника, который не является Лидером или ботом.",
        )
        give = role not in person.roles
        ref = secrets.token_hex(8)
        for token,row in list(appointments.items()):
            if row[0] <= now() or row[4] == i.user.id:
                appointments.pop(token,None)
        appointments[ref] = (now() + 30, person.id, role.id, give, i.user.id, g.id)
        text = (
            ("Выдать" if give else "Снять")
            + " роль "
            + role.mention
            + " • "
            + person.mention
            + "?"
        )
        if give and role.permissions.administrator:
            text += " ⚠ Роль предоставляет полный доступ Discord."
        return await private_window.respond(i,
            text,
            ephemeral=True,
            allowed_mentions=d.AllowedMentions.none(),
            view=b.buttons(
                "support.techyes." + ref + "|Да, подтвердить",
                "support.techno." + ref + "|Отмена",
            ),
        )
    data = appointments.get(a[1])
    b.check(
        data and data[0] >= now() and data[2] == role.id and data[4:] == (i.user.id,g.id),
        "Подтверждение устарело. Откройте настройки заново.",
    )
    appointments.pop(a[1],None)
    if a[0] == "techno":
        return await private_window.respond(i, "Отменено.", ephemeral=True)
    await private_window.defer(i, ephemeral=True, thinking=True)
    person = g.get_member(data[1])
    b.check(
        person and not ac.leader(person, b.s) and (role not in person.roles) == data[3],
        "Состав изменился. Выберите сотрудника заново.",
    )
    if data[3]:
        b.check(i.user.id==g.owner_id or role.permissions <= i.user.guild_permissions,
                "Эта роль даёт дополнительные права Discord. Её выдаёт владелец сервера.")
        await person.add_roles(
            role, reason=f"Назначение технического администратора · {i.user.id}"
        )
    else:
        await person.remove_roles(
            role, reason=f"Снятие технического администратора · {i.user.id}"
        )
    answer = ("Назначен" if data[3] else "Снят") + " • " + person.display_name
    health.log(
        b, g, i.user.id, "Технический администратор", answer + " • " + str(person.id)
    )
    await private_window.follow(i,
        answer, ephemeral=True, allowed_mentions=d.AllowedMentions.none()
    )


def config(b):
    return b.buttons(
        "support.edit|Шаблоны",
        "support.timers|Напоминания",
        "support.raid|Рейд-лидеры",
        "support.delegate|Независимый сотрудник",
        "support.stats.7|Статистика",
        "support.repair|Сверить права",
    )


async def route(b, i, args, x):
    g = i.guild or b.bot.get_guild(b.s["guild"])
    m = i.user
    uid = m.id
    s = b.s
    b.check(
        g and g.id == s.get("guild"),
        "Поддержка ещё не настроена. Попросите владельца выполнить /setup.",
    )
    a = args or ["home"]
    op = a[0]
    val = (i.data.get("values") or [""])[0]
    rows = tickets(b)
    if not i.guild:
        b.check(
            op in ("reopen", "score")
            and len(a) == 2
            and g.get_member(uid)
            and rows.get(a[1], {}).get("author") == uid,
            "Действие недоступно. Откройте /support на сервере.",
        )
    admin = ac.level(s, m) == 3
    native_admin = bool(i.guild and discord_admin(b, m))
    templates = s.setdefault("support_templates", defaults.copy())

    async def say(text="", view=None, embed=None):
        send = private_window.follow if i.response.is_done() else private_window.respond
        kw = dict(ephemeral=True, allowed_mentions=d.AllowedMentions.none())
        if view is not None:
            kw["view"] = view
        if embed:
            kw["embed"] = embed
        return await send(i, text or None, **kw)

    if op in ("tech", "techpick", "techyes", "techno"):
        return await appoint(b, i, a, val)
    if op == "existing":
        links=["support.mine|Мои обращения"]
        if staff(b,m):
            links.extend(["support.queue|Открытые","support.archive|Архив"])
        return await say("Приём отключён. Ранее созданные обращения доступны.",b.buttons(*links))
    if op == "home":
        v = b.buttons(*panel(b, g)[2])
        if staff(b, m):
            v.add_item(d.ui.Button(label="Очередь", custom_id="b7:support.queue"))
        return await say(
            "Выберите тип обращения. Ответы сохраняются здесь даже при закрытых ЛС.", v
        )
    if op == "rules":
        return await say(
            "Опишите ситуацию без паролей и кодов базы. Для анонимности не указывайте свой ник, профиль и личные данные в доказательствах. Связь с автором хранится в базе. До трёх активных обращений, одно на категорию. Ответы доступны через /support."
        )
    if op in (
        "config",
        "edit",
        "template",
        "timers",
        "raid",
        "delegate",
        "setdelegate",
        "repair",
    ):
        b.check(
            admin, "Настройки поддержки доступны Лидеру и техническому администратору."
        )
        if op == "config":
            return await say(
                "**Поддержка** • рейд-лидеры "
                + ("включены" if s.get("support_raid") else "выключены")
                + "\nИнтервалы в минутах • "
                + str(s.get("support_times", [15, 30, 60, 1440])),
                config(b),
            )
        if op == "edit":
            v = b.buttons("support.template.add|Добавить")
            options(v, "template", "Изменить шаблон", list(enumerate(templates)))
            return await say("Для удаления очистите текст выбранного шаблона.", v)
        if op == "template":
            idx = a[1] if len(a) > 1 else val
            if x is None:
                return await i.response.send_modal(
                    form(
                        "template." + idx + "." + str(s.get("support_rev", 0)),
                        "Быстрый ответ",
                        (
                            "Текст • очистить для удаления",
                            None if idx == "add" else templates[int(idx)],
                            True,
                        ),
                    )
                )
            b.check(
                a[2] == str(s.get("support_rev", 0)),
                "Шаблоны изменились. Откройте настройки заново.",
            )
            if idx == "add":
                b.check(
                    x[0] and len(templates) < 25, "Введите текст. Максимум 25 шаблонов."
                )
                templates.append(x[0])
            elif x[0]:
                templates[int(idx)] = x[0]
            else:
                templates.pop(int(idx))
            s["support_rev"] = s.get("support_rev", 0) + 1
        if op == "timers":
            if x is None:
                return await i.response.send_modal(
                    form(
                        "timers",
                        "Напоминания",
                        (
                            "Штаб, исполнитель, Лидер, автор • минуты",
                            " ".join(
                                map(str, s.get("support_times", [15, 30, 60, 1440]))
                            ),
                            False,
                        ),
                    )
                )
            nums = x[0].split()
            b.check(
                len(nums) == 4
                and all(v.isdecimal() and 1 <= int(v) <= 43200 for v in nums)
                and sorted(set(map(int, nums))) == list(map(int, nums)),
                "Неверные интервалы. Введите четыре возрастающих числа, например 15 30 60 1440.",
            )
            s["support_times"] = list(map(int, nums))
        if op in ("delegate", "setdelegate"):
            b.check(
                uid == g.owner_id or ac.technician(b.s,i.user),
                "Независимого сотрудника выбирает владелец Discord-сервера.",
            )
            if op == "delegate":
                v = b.buttons("support.setdelegate.clear|Снять назначение")
                v.add_item(
                    d.ui.UserSelect(
                        custom_id="b7:support.setdelegate",
                        placeholder="Сотрудник для жалоб на Лидера",
                    )
                )
                return await say("Выберите сотрудника из штаба.", v)
            if len(a) > 1:
                s.pop("support_delegate", None)
            else:
                person = g.get_member(int(val))
                b.check(
                    person and staff(b, person) and person.id != uid and not person.bot,
                    "Выберите другого сотрудника штаба.",
                )
                s["support_delegate"] = person.id
        if op == "raid":
            s["support_raid"] = not s.get("support_raid")
        if op == "repair":
            await private_window.defer(i, ephemeral=True, thinking=True)
            s.pop("support_applied", None)
            await migrate(b, g)
        for z in rows.values():
            if z["state"] != 7:
                z["dirty"] = True
        b.db.save()
        await say("Настройки сохранены.", config(b))
        return health.log(b, g, uid, "Настройки поддержки", op + " • сохранено")
    if op == "stats":
        b.check(staff(b, m), "Статистика доступна сотрудникам поддержки.")
        return await say(
            analytics(b, int(a[1])),
            b.buttons(
                "support.stats.7|7 дней",
                "support.stats.30|30 дней",
                "support.stats.90|90 дней",
            ),
        )
    if op in ("mine", "history", "queue", "archive"):
        review = op in ("queue", "archive")
        if review:
            b.check(staff(b, m), "Очередь доступна сотрудникам поддержки.")
        page = int(a[1]) if len(a) > 1 else 0
        data = [
            (n, z)
            for n, z in reversed(list(rows.items()))
            if (allowed(b, m, z) if review else z["author"] == uid)
            and ((z["state"] >= 5) == (op in ("archive", "history")))
        ]
        v = b.buttons(
            *([f"support.{op}.{page - 1}|Назад"] if page else []),
            *(
                [f"support.{op}.{page + 1}|Далее"]
                if len(data) > (page + 1) * 25
                else []
            ),
            *(
                [
                    "support.queue|Открытые",
                    "support.archive|Архив",
                    "support.stats.7|Статистика",
                ]
                if review
                else ["support.home|Поддержка"]
            ),
        )
        options(
            v,
            "detail",
            "Открыть обращение",
            [
                (n, f"№{n} • {types[z['kind']]} • {states[z['state']]}")
                for n, z in data[page * 25 : page * 25 + 25]
            ],
        )
        return await say(f"Обращений в разделе • {len(data)}", v)
    if op in ("create", "target", "new"):
        b.check(
            ac.enabled(s, "tickets"),
            "Приём обращений приостановлен. Обратитесь к штабу.",
        )
        kind = val if op == "create" else a[1]
        b.check(kind in types, "Тип обращения устарел. Откройте /support.")
        if op == "create" and kind in ("report", "boss"):
            v = b.buttons()
            v.add_item(
                d.ui.UserSelect(
                    custom_id="b7:support.target." + kind,
                    placeholder="Выберите участника",
                )
            )
            return await say("На кого подаётся жалоба?", v)
        targetid = val if op == "target" else (a[2] if len(a) > 2 else "0")
        target = g.get_member(int(targetid)) if targetid != "0" else None
        if (kind in ("boss", "report") and op != "new") or targetid != "0":
            b.check(
                target and target.id != uid and not target.bot,
                "Участник недоступен. Выберите другого игрока.",
            )
        if x is None:
            return await i.response.send_modal(
                form(
                    f"new.{kind}.{targetid}",
                    types[kind],
                    (
                        "Описание без личных данных"
                        if kind == "anon"
                        else "Опишите ситуацию",
                        None,
                        False,
                    ),
                    ("Дополнения или ссылка на доказательства", None, True),
                )
            )
        await private_window.defer(i, ephemeral=True, thinking=True)
        async with gate:
            num, z = new_case(b, m, kind, x, target)
        return await say(
            f"Обращение №{num} зарегистрировано. Статус и переписка доступны в «Мои обращения».",
            b.buttons("support.mine|Мои обращения"),
        )
    num = a[1] if len(a) > 1 else val
    z = rows.get(num)
    # Native administrators may close even their own case. Do not grant
    # access to its author, assignment, replies or the normal review controls.
    if native_admin and z and (op == "adminclose" or (op == "stateask" and len(a) > 2 and a[2] == "5")):
        b.check(z["state"] < 5, "Обращение уже закрыто.")
        token = secrets.token_hex(8)
        for key, entry in list(pending.items()):
            if entry[0] < now():
                pending.pop(key, None)
        pending[token] = (now()+30, uid, num, len(z["log"]), "", 5)
        return await say("Закрыть обращение №" + num + "? Действие будет записано в журнал.", b.buttons(
            f"support.admincommit.{num}.{token}|Подтвердить закрытие"))
    if op == "admincommit":
        b.check(native_admin and z and len(a) == 3, "Требуется право Discord «Администратор».")
        await private_window.defer(i, ephemeral=True, thinking=True)
        async with gate:
            item = pending.pop(a[2], None)
            b.check(item and item[0] >= now() and item[1:4] == (uid, num, len(z["log"]))
                    and item[4:] == ("", 5) and z["state"] < 5
                    and discord_admin(b, m), "Подтверждение устарело.")
            change(z, 5, uid, "Закрыто администратором Discord")
            b.db.save()
        health.log(b, g, uid, "Поддержка №" + num, "Закрыто администратором Discord")
        return await say(f"Обращение №{num} закрыто.")
    b.check(
        z and (z["author"] == uid or allowed(b, m, z)),
        "Обращение недоступно. Откройте свою очередь через /support.",
    )
    owner = z["author"] == uid
    if op == "detail":
        page = int(a[2]) if len(a) > 2 else 0
        action = f"support.detail.{num}."
        v = b.buttons(
            *([action + str(page - 1) + "|Новее"] if page else []),
            *(
                [action + str(page + 1) + "|Ранее"]
                if (page + 1) * 3 < len(z["log"])
                else []
            ),
        )
        if owner:
            if z["state"] < 5:
                v.add_item(
                    d.ui.Button(
                        label="Дополнить обращение", custom_id="b7:support.add." + num
                    )
                )
                if native_admin:
                    v.add_item(d.ui.Button(label="Закрыть", custom_id="b7:support.adminclose." + num))
            else:
                v.add_item(
                    d.ui.Button(
                        label="Проблема осталась", custom_id="b7:support.reopen." + num
                    )
                )
                if not z.get("score"):
                    options(
                        v,
                        "score." + num,
                        "Оценить ответ",
                        [(k, "⭐" * k) for k in range(1, 6)],
                    )
        elif z["state"] < 5:
            v = controls(b, num, z)
            if page:
                v.add_item(
                    d.ui.Button(
                        label="Новее", custom_id="b7:" + action + str(page - 1), row=3
                    )
                )
            if (page + 1) * 3 < len(z["log"]):
                v.add_item(
                    d.ui.Button(
                        label="Ранее", custom_id="b7:" + action + str(page + 1), row=3
                    )
                )
        return await say(
            history(z, page), v if v.children else None, format_card(num, z, owner)
        )
    if owner:
        b.check(
            op in ("score", "reopen", "add"),
            "Своё обращение нельзя рассматривать. Дождитесь ответа другого сотрудника.",
        )
        if op == "add" and x is None:
            return await i.response.send_modal(
                form(
                    "add." + num, "Дополнение", ("Сообщение для поддержки", None, False)
                )
            )
    else:
        b.check(
            z["state"] < 5 or op in ("stateask", "commit"),
            "Обращение уже закрыто. Откройте архив.",
        )
        if op == "assign":
            v = b.buttons()
            v.add_item(
                d.ui.UserSelect(
                    custom_id="b7:support.transfer." + num,
                    placeholder="Ответственный сотрудник",
                )
            )
            return await say("Выберите сотрудника.", v)
        if op == "reply" and x is None:
            return await i.response.send_modal(
                form(
                    "reply." + num,
                    "Ответ сотрудника",
                    ("Сообщение автору", None, False),
                )
            )
        if op in ("reply", "quick", "state", "stateask"):
            b.check(
                not z["agent"] or z["agent"] == uid or admin,
                "Обращение уже взял другой сотрудник. Попросите его передать дело.",
            )
            msg = (
                (templates[int(val)] if op == "quick" else x[0])
                if op in ("reply", "quick")
                else ""
            )
            idx = (
                int(val if op == "state" else a[2])
                if not msg
                else (1 if z["state"] == 0 else z["state"])
            )
            b.check(
                0 <= idx < len(states) and (z["state"] < 5 or idx == 7),
                "Статус изменился. Откройте очередь.",
            )
            for key, entry in list(pending.items()):
                if entry[0] < now():
                    pending.pop(key, None)
            token = secrets.token_hex(8)
            pending[token] = (now() + 30, uid, num, len(z["log"]), msg, idx)
            return await say(
                "**Подтвердите в течение 30 секунд**\n" + (msg or states[idx]),
                b.buttons(
                    f"support.commit.{num}.{token}|Да, подтвердить",
                    f"support.abort.{num}.{token}|Отмена",
                ),
            )
    await private_window.defer(i, ephemeral=True, thinking=True)
    async with gate:
        if owner:
            if op == "score":
                b.check(
                    z["state"] >= 5
                    and not z.get("score")
                    and val in "12345"
                    and len(val) == 1,
                    "Оценка уже сохранена или дело открыто.",
                )
                z["score"] = int(val)
                b.db.save()
                return await say("Спасибо за оценку!")
            if op == "reopen":
                from bunker_installation import active
                b.check(
                    active(s,"tickets") and ac.enabled(s, "tickets"), "Приём временно закрыт. Повторите позже."
                )
                b.check(
                    not any(
                        other["author"] == uid
                        and other["kind"] == z["kind"]
                        and other["state"] < 5
                        for other in rows.values()
                    ),
                    "Открыт тикет того же типа. Дополните его в /support.",
                )
                b.check(z["state"] >= 5, "Обращение уже открыто.")
                z["reopens"] = z.get("reopens", 0) + 1
                for field in ("outcome", "score", "resolved"):
                    z.pop(field, None)
                change(z, 0, 0, "Проблема осталась", False)
                z["agent"] = 0
            else:
                b.check(
                    op == "add" and z["state"] < 5 and x and x[0].strip(),
                    "Обращение закрыто или текст пуст. Проверьте историю.",
                )
                b.check(
                    now() - z.get("last_user", 0) >= 10,
                    "Дополнение уже получено. Подождите 10 секунд.",
                )
                z["last_user"] = now()
                change(z, 1 if z["state"] == 3 else z["state"], 0, x[0], False)
        else:
            b.check(allowed(b, m, z), "Обращение передано другой группе.")
            if op in ("commit", "abort"):
                item = pending.pop(a[2], None)
                b.check(
                    item
                    and item[0] >= now()
                    and item[1:4] == (uid, num, len(z["log"])),
                    "Подтверждение устарело. Откройте обращение снова.",
                )
                if op == "abort":
                    return await say("Изменения отменены.")
                _, _, _, _, msg, idx = item
                b.check(z["state"] < 5 or idx == 7, "Дело уже закрыто.")
                if msg:
                    z.setdefault("first", now())
                if idx == 4:
                    z["agent"] = 0
                    z["escalated"] = True
                elif not z["agent"]:
                    z["agent"] = uid
                change(z, idx, uid, msg or states[idx])
            elif op in ("claim", "transfer"):
                b.check(z["state"] < 5, "Обращение уже закрыто.")
                person = m if op == "claim" else g.get_member(int(val))
                b.check(
                    person and allowed(b, person, z),
                    "Этот сотрудник не может рассматривать дело. Выберите другого.",
                )
                b.check(
                    not z["agent"]
                    or (op == "transfer" and (z["agent"] == uid or admin)),
                    "Обращение уже взято. Обратитесь к ответственному.",
                )
                z["agent"] = person.id
                change(z, 1, uid, "Назначен сотрудник " + person.display_name)
            else:
                raise ValueError("Кнопка устарела. Откройте /support.")
        b.db.save()
    await say(f"№{num} • сохранено. {states[z['state']]}")
    if not owner:
        health.log(b, g, uid, "Поддержка №" + num, states[z["state"]] + " • " + op)


async def tick(b, g):
    if gate.locked() or not b.s.get("ready"):
        return
    async with gate:
        t = now()
        for token, item in list(pending.items()):
            if item[0] < t:
                pending.pop(token, None)
        processed = 0
        for num, z in list(tickets(b).items()):
            state = z["state"]
            if state < 5:
                if z.get("agent") and not (
                    g.get_member(z["agent"]) and allowed(b, g.get_member(z["agent"]), z)
                ):
                    z["agent"] = 0
                    change(z, 0, 0, "Сотрудник недоступен. Дело возвращено в очередь.")
                deadlines = b.s.get("support_times", [15, 30, 60, 1440])
                for j, minutes in enumerate(deadlines):
                    if (
                        (state == 3) != (j == 3)
                        or j in z["alerts"]
                        or t - z["changed"] < minutes * 60
                    ):
                        continue
                    z["alerts"].append(j)
                    b.db.save()
                    if j == 3:
                        z["log"].append(
                            [
                                t,
                                0,
                                "Ждём ваш ответ. Без ответа через сутки дело уйдёт в архив.",
                            ]
                        )
                        z.update(dirty=True, notify=True)
                    else:
                        recipients = [
                            m
                            for m in g.members
                            if allowed(b, m, z)
                            and (
                                (j == 0 and not z["agent"])
                                or (j == 1 and m.id == z["agent"])
                                or (j == 2 and ac.leader(m, b.s))
                            )
                        ]
                        for m in recipients[:5]:
                            try:
                                await m.send(
                                    f"БУНКЕР • {g.name} • №{num} ждёт решения. Откройте /support → Очередь.",
                                    allowed_mentions=d.AllowedMentions.none(),
                                )
                            except d.HTTPException:
                                logging.info("ЛС сотрудника закрыты")
                if state == 3 and t - z["changed"] >= deadlines[3] * 60 + 86400:
                    change(z, 7, 0, "Архивировано без ответа")
            if state in (5, 6) and t - z["changed"] >= 86400:
                change(z, 7, 0, "Архивировано")
            if state < 7 and b.running04("tickets") and not g.get_channel(z.get("channel", 0)):
                z["dirty"] = True
            if z.get("dirty") and t >= z.get("retry", 0):
                if processed >= 2:
                    continue
                processed += 1
                z["retry"] = t + 30
                try:
                    await flush(b, g, num, z)
                except (d.HTTPException, OSError, ValueError, TypeError):
                    logging.exception("Не удалось обновить обращение %s", num)
                    continue
                if not z.get("dirty"):
                    z.pop("retry", None)
                b.db.save()
