from ..core import window as private_window
import render_budget
import asyncio, time, io, re, copy, logging
import discord as d
from ..core.layout import base, staff, has, rights, channel, admin
from ..cogs import cards as cards73

ZONE = "ГОСТЕВАЯ ЗОНА"
ROLE = "Гость"
CHAT = "гостевое-общение"
VOICE = "Гостевой вход"
gate = asyncio.Lock()
bursts = {}


def guest(s, m):
    return any(r.id == s["roles"].get(ROLE) for r in getattr(m, "roles", []))


def inside(s, c):
    return c.id == s["cats"].get(ZONE) or getattr(c, "category_id", None) == s[
        "cats"
    ].get(ZONE, -1)


async def isolate(s, c):
    if s.get('safe_install') or not s.get("guest73") or exempt(s, c):
        return
    r = c.guild.get_role(s["roles"].get(ROLE, 0))
    if r and not r.permissions.administrator and c.permissions_for(r).view_channel:
        ow = c.overwrites_for(r)
        ow.view_channel = False
        await c.set_permissions(r, overwrite=ow, reason="Гости • только гостевая зона")


async def setup_zone(g, db, *, isolate_existing=True):
    s = db.s
    r = g.get_role(s["roles"].get(ROLE, 0))
    if not r:
        r = await g.create_role(
            name="◆ 〡 Гость / Кандидат",
            permissions=d.Permissions.none(),
            colour=d.Colour(0xED9B49),
        )
        s["roles"][ROLE] = r.id
        db.save()
        for _ in range(30):
            if g.get_role(r.id):
                break
            await asyncio.sleep(0.2)
        else:
            raise ValueError("Повторите /setup после появления роли Гость.")
    cat = g.get_channel(s["cats"].get(ZONE, 0))
    ow = rights(g, s, base + [ROLE], False, True)
    ow[r].mention_everyone = False
    ow[r].create_instant_invite = False
    if r.permissions.value:
        raise ValueError("Уберите общесерверные права у роли Гость.")
    if not cat:
        cat = await g.create_category("02 ━━━ " + ZONE, overwrites=ow, **({'position':1} if isolate_existing else {}))
        s["cats"][ZONE] = cat.id
        s.setdefault("owned04",{})[str(cat.id)]=["cats",ZONE]
        db.save()
    for key, title, create in [
        (CHAT, "общение", g.create_text_channel),
        (VOICE, "Создать", g.create_voice_channel),
    ]:
        c = channel(g, s, key)
        if not c:
            c = await create(title, category=cat, overwrites=ow)
            s["channels"][key] = c.id
            s.setdefault("owned04",{})[str(c.id)]=["channels",key]
            db.save()
        elif c.category_id != cat.id:
            raise ValueError("Верните гостевой канал в гостевую категорию.")
    s["guest73"] = True
    if isolate_existing:
        for c in sorted(g.channels, key=lambda x: not isinstance(x, d.CategoryChannel)):
            await isolate(s, c)
    db.save()


def validate(s, m, r):
    if s.get("lock74"):
        raise ValueError(
            "Гостевой вход временно ограничен. Уточните у штаба, когда вход откроется, и нажмите «Войти как гость» повторно."
        )
    g = m.guild
    if m.bot:
        raise ValueError(
            "Ботам нельзя выдавать гостевую роль. Войдите с личной учётной записи Discord."
        )
    if has(s, m, base):
        raise ValueError(
            "Вы уже в клане, поэтому гостевая роль вам не нужна. "
            "Для общения откройте «БУНКЕР» → «общение». "
            "Если вы вышли из клана, попросите штаб проверить и снять прежнюю роль."
        )
    if str(m.id) in s.get("guestban", []):
        raise ValueError(
            "Гостевой доступ заблокирован штабом. Обратитесь к модератору сервера для пересмотра ограничения."
        )
    if not r:
        raise ValueError(
            "Роль «Гость» не найдена. Штабу нужно восстановить структуру через /setup."
        )
    if r.permissions.value:
        raise ValueError(
            "Вход приостановлен. Штабу нужно убрать лишние права роли «Гость»."
        )
    if not s.get("guest73") or not r.is_assignable():
        raise ValueError(
            "Штабу нужно выполнить /setup и проверить положение роли бота."
        )
    test = copy.copy(m)
    test._roles = d.utils.SnowflakeList([*m._roles, r.id])
    if any(
        not exempt(s, c) and c.permissions_for(test).view_channel for c in g.channels
    ):
        raise ValueError(
            "Другие права открывают каналы за пределами гостевой зоны. Обратитесь к штабу."
        )
    for key in (CHAT, VOICE):
        c = channel(g, s, key)
        if not c or not inside(s, c) or not c.permissions_for(test).view_channel:
            raise ValueError("Гостевая зона недоступна. Сообщите штабу.")


def gif(data):
    return d.File(io.BytesIO(data), filename="bunker.gif")


async def run(i, k, args, x, db, journal, buttons, reply):
    s = db.s
    g = i.guild
    m = i.user
    r = g.get_role(s["roles"].get(ROLE, 0))
    chat = channel(g, s, CHAT)
    if k == "guest":
        if guest(s, m):
            if not chat:
                raise ValueError(
                    "Роль уже выдана, но чат удалён. Попросите штаб восстановить гостевую зону."
                )
            return await reply(i, "Вы уже гость. Ваш канал " + chat.mention)
        validate(s, m, r)
        v = buttons("guestyes|Принять правила и войти как гость", "guestno|Отказаться")
        v.children[0].style = d.ButtonStyle.success
        v.children[1].style = d.ButtonStyle.danger
        v.add_item(
            d.ui.Button(label="Правила Discord", url="https://discord.com/guidelines")
        )
        try:
            graphic = {"file": gif(await render_budget.render(cards73.gate, False))}
        except Exception:
            logging.exception("Правила гостей")
            graphic = {}
        return await private_window.follow(i,
            m.mention
            + " Общайтесь уважительно. Запрещены унижения, травля, спам, публикация чужих личных данных и материалы 18+. Соблюдайте правила Discord. Принять и войти?",
            ephemeral=True,
            allowed_mentions=d.AllowedMentions(users=[m], roles=False, everyone=False),
            **graphic,
            view=v,
        )
    if k in ("guestyes", "guestno"):
        if not i.message or not i.message.flags.ephemeral:
            raise ValueError("Откройте правила заново.")
        if k == "guestno":
            return await i.edit_original_response(
                content="Вы отказались. Доступ не изменён.", view=None, attachments=[]
            )
        async with gate:
            validate(s, m, r)
            if not guest(s, m):
                await m.add_roles(r, reason="Bunker74:guest")
                s.setdefault("guestaccepted", {})[str(m.id)] = int(time.time())
                db.save()
                journal.emit(
                    "roles", "Гостевой доступ выдан", f"{m.display_name} · {m.id}"
                )
        v = d.ui.View(timeout=None)
        v.add_item(d.ui.Button(label="Открыть общение", url=chat.jump_url))
        try:
            attachments = [gif(await render_budget.render(cards73.gate, True))]
        except Exception:
            logging.exception("Гостевая GIF")
            attachments = []
        return await i.edit_original_response(
            content="Добро пожаловать, " + m.mention + "! " + chat.mention,
            attachments=attachments,
            view=v,
        )
    if k == "guestvoice":
        return await reply(
            i,
            "Подключитесь к " + channel(g, s, VOICE).mention + " для создания комнаты.",
        )
    if not has(s, m, staff) or not r:
        raise ValueError("Только для штаба после /setup.")
    banned = s.setdefault("guestban", [])
    if k == "guests":
        rooms = [
            g.get_channel(int(cid)) for cid, z in s["rooms"].items() if z.get("guest")
        ]
        return await reply(
            i,
            f"Гостей {len(r.members)} · Комнат {len(rooms)} · Блокировок {len(banned)}\n"
            + " ".join(c.mention for c in rooms if c)
            + "\n"
            + " ".join(u.mention for u in r.members[:45])
            + "\nБлокировки "
            + ", ".join(banned[:20]),
            [
                "guestblock|Заблокировать",
                "guestfree|Разблокировать",
                "guestremove|Снять роль",
            ],
        )
    if not has(s, m, staff):
        raise ValueError("Гостями управляет штаб.")
    uid = str(int(x[0]))
    target = g.get_member(int(uid))
    if target and has(s, target, staff) and not admin(m):
        raise ValueError("Решение по руководству принимает Лидер.")
    async with gate:
        if k == "guestblock" and uid in banned:
            raise ValueError("Участник уже в списке блокировок.")
        if k == "guestremove" and (not target or not guest(s, target)):
            raise ValueError("Участника нет на сервере или гостевая роль уже снята.")
        if k == "guestfree":
            if uid not in banned:
                raise ValueError("Блокировка для этого участника не установлена.")
            if uid in banned:
                banned.remove(uid)
        else:
            if target and guest(s, target):
                await target.remove_roles(r, reason="Bunker74:guest")
                if (
                    target.voice
                    and target.voice.channel
                    and inside(s, target.voice.channel)
                ):
                    await target.move_to(None)
            if k == "guestblock" and uid not in banned:
                banned.append(uid)
        db.save()
    journal.emit(
        "roles",
        {
            "guestblock": "Гость заблокирован",
            "guestfree": "Блокировка снята",
            "guestremove": "Гостевой доступ снят",
        }[k],
        f"Исполнитель {m.display_name} · {m.id}",
        "Участник " + uid,
    )
    return await reply(
        i,
        {
            "guestblock": "Гостевой вход заблокирован.",
            "guestfree": "Блокировка снята. Участник может принять правила заново.",
            "guestremove": "Гостевая роль снята.",
        }[k],
    )


async def moderate(s, m):
    if (
        not s.get('guest73')
        or not m.guild
        or m.guild.id != s["guild"]
        or m.author.bot
        or not inside(s, m.channel)
        or not guest(s, m.author)
    ):
        return
    now = time.monotonic()
    times = bursts[m.author.id] = [
        t for t in bursts.get(m.author.id, []) if now - t < 6
    ] + [now]
    if (
        len(times) > 5
        or re.search(
            r"discord(?:app)?\.com/invite/|discord\.gg/|@everyone|@here",
            m.content,
            re.I,
        )
        or len(m.mentions) > 4
    ):
        await m.delete()


async def cleanup(s, m):
    if m.voice and m.voice.channel and inside(s, m.voice.channel):
        await m.move_to(None)
    for c in list(m.guild.channels):
        if inside(s, c) and not isinstance(c, d.CategoryChannel) and m in c.overwrites:
            await c.set_permissions(m, overwrite=None, reason="Снят гостевой доступ")


def exempt(s, c):
    return (
        inside(s, c)
        or c.id == s["cats"].get("ПОДДЕРЖКА")
        or c.id
        in [s["channels"].get(k) for k in ("вступить-в-клан", "устав", "тикеты")]
    )
