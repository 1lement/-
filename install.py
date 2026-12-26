import logging
from .core import dispatch as dispatch

"""Owner-confirmed rebuild. Never derive deletion targets from channel names."""

import time, sqlite3, secrets, json, io, asyncio
from pathlib import Path
import discord as d
from .core.layout import *
from .core.engine import Store
from .cogs import guests as guests

pending = {}


def inventory(s, g):
    ids = {v for k, v in s["channels"].items() if k != "мейн"}
    ids.update(map(int, s["rooms"]))
    for z in s["cases"].values():
        ids.update([z.get("c"), z.get("voice")])
    ids.update(z["id"] for z in s.get("ai", {}).values())
    ids.discard(s["channels"].get("мейн"))
    out = []
    for kind, keys in [
        ("channel", ids),
        ("category", s["cats"].values()),
        (
            "role",
            set(s["roles"].values())
            - set(s.get("external_roles", []))
            - set(s.get("preserved", [])),
        ),
    ]:
        for key in sorted(set(filter(None, keys))):
            c = g.get_role(key) if kind == "role" else g.get_channel(key)
            if not c:
                continue
            if kind == "role" and (
                c.managed or c.is_default() or not c.is_assignable()
            ):
                raise ValueError("Проверьте иерархию роли " + c.name)
            if kind != "role" and (kind == "category") != isinstance(
                c, d.CategoryChannel
            ):
                raise ValueError("Ошибка привязки " + c.name)
            if key in [
                getattr(g.rules_channel, "id", 0),
                getattr(g.public_updates_channel, "id", 0),
            ]:
                raise ValueError(
                    "Перенесите системные каналы сообщества за пределы Бункера."
                )
            out.append([kind, key, c.name])
    return out


def backup(b, g):
    folder = getattr(b, "folder", Path("data")) / ("snapshot-" + str(time.time_ns()))
    folder.mkdir(parents=True)
    b.db.save()
    b.db.backup(str(folder / "bunker7.db"))
    with sqlite3.connect(folder / "journal.db") as target:
        b.journal.sql.backup(target)
    target.close()
    data = {
        "roles": [
            [r.id, r.name, r.permissions.value, r.position, r.colour.value]
            for r in g.roles
        ],
        "members": {m.id: [r.id for r in m.roles] for m in g.members},
        "channels": [
            [
                c.id,
                c.name,
                c.category_id,
                c.position,
                str(c.type),
                [[k.id, *[p.value for p in v.pair()]] for k, v in c.overwrites.items()],
            ]
            for c in g.channels
        ],
    }
    (folder / "server.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf8"
    )
    return str(folder)


async def reconcile(b, g):
    s = b.s
    if s.get('safe_install'):
        return  # Never rewrite permissions or move objects on an integrated server.
    for name, rid in s["roles"].items():
        r = g.get_role(rid)
        if (
            r
            and name in base + jobs + ["Гость"]
            and r.name != title_role(name)
            and rid not in s.get("external_roles", [])
            and rid not in s.get("preserved", [])
        ):
            await r.edit(name=title_role(name), reason="БУНКЕР")
    for n, (category, items) in enumerate(layout.items(), 1):
        cat = g.get_channel(s["cats"][category])
        if not cat:
            raise ValueError("Повторите обновление после синхронизации Discord.")
        roles = (
            staff + ["Основа"]
            if category == "ОСНОВНОЙ СОСТАВ"
            else staff
            if n >= 7 and category != "НЕЙРОСЕТЬ"
            else base
        )
        for name in [None] + items.split():
            if name in ("мейн","обновления"):
                continue
            c = channel(g, s, name) if name else cat
            if not c:
                raise ValueError("Не найден канал. Повторите /setup.")
            chat = bool(
                name
                and (
                    name[0].isupper()
                    or name
                    in ("справочник", "общение", "медиа", "основной-чат", "сдача-фарма")
                )
            )
            ow = channel_permissions(g, s, category, name, chat)
            opts = {}
            if c.overwrites != ow:
                opts["overwrites"] = ow
            if not name and c.name != category_name(n, category):
                opts["name"] = category_name(n, category)
            if name and c.category_id != cat.id:
                opts["category"] = cat
            if name and c.name != channel_name(name):
                opts["name"] = channel_name(name)
            if opts:
                await dispatch.send(c.edit, **opts, reason="Bunker74:setup")
    for key in (guests.ZONE, guests.CHAT, guests.VOICE):
        c = g.get_channel(s["cats"][key]) if key == guests.ZONE else channel(g, s, key)
        ow = rights(g, s, base + ["Гость"], False, True)
        role = g.get_role(s["roles"]["Гость"])
        ow[role].mention_everyone = False
        ow[role].create_instant_invite = False
        title = {
            guests.ZONE: "02 ━━━ " + guests.ZONE,
            guests.CHAT: "общение",
            guests.VOICE: "Создать",
        }[key]
        if c.overwrites != ow or c.name != title:
            await c.edit(name=title, overwrites=ow, reason="Bunker74:setup")
    for cid, r in list(s["rooms"].items()):
        c = g.get_channel(int(cid))
        if c:
            await c.edit(overwrites=await b.roomrights(c, r))
    for p in s["panels"].values():
        p["sig"] = ""
    s["console74"] = s["channels"]["консоль"]
    s["version"] = "8.0"
    b.db.save()


async def reset(b, g, plan):
    s = b.s
    b.core74.memory.clear()
    b.mod74.pending.clear()
    s["ready"] = False
    s["rebuild"] = plan
    b.db.save()
    if getattr(b, "voice_ai", None):
        await b.voice_ai.stop()
        b.voice_ai.log.clear()
    while plan:
        kind, key, _ = plan[0]
        obj = g.get_role(key) if kind == "role" else g.get_channel(key)
        if obj:
            try:
                await dispatch.send(
                    obj.delete, reason="Bunker • подтверждено владельцем"
                )
            except d.NotFound:
                logging.info(
                    "Операция пропущена, используется резервный вариант", exc_info=True
                )
        plan.pop(0)
        b.db.save()
    import portal
    portal.revoke(g.id)
    portal.path(g.id).unlink(missing_ok=True)
    b.steam_login.tickets.clear()
    main = s["channels"].get("мейн")
    fresh = Store(":memory:")
    s.clear()
    s.update(fresh.s)
    fresh.db.close()
    s["guild"] = g.id
    s["schema"] = 2
    if main and g.get_channel(main):
        s["channels"]["мейн"] = main
    b.db.online.clear()
    pending.clear()
    if hasattr(b, "console8"):
        b.console8.pending.clear()
    b.journal.flags = s.setdefault("logging72", {})
    b.journal.joined.clear()
    b.journal.sql.executescript(
        "DELETE FROM queue;DELETE FROM messages;DELETE FROM records;"
    )
    b.db.save()


async def execute(b, i, mode="upgrade", args=(), x=()):
    g = i.guild
    s = b.s
    if s.get('safe_install') and mode != 'snapshot':
        raise ValueError('Защищённая установка: используйте /setup. Автоматический сброс и изменение старой структуры отключены.')
    b.check(
        admin(i.user) and not b.busy and s["guild"] in (0, g.id),
        "Только Лидер. Проверьте незавершённые операции.",
    )
    b.check(
        g.me.guild_permissions.administrator and "COMMUNITY" in g.features,
        "Нужны сообщество и права администратора у бота.",
    )
    if mode == "snapshot":
        b.check(admin(i.user))
        return await b.reply(i, "Сохранено в " + backup(b, g))
    b.check(not s.get("radio"), "Сначала завершите /comms_lock.")
    b.check(not s.get("lock74"), "Сперва снимите ограничения чатов.")
    if mode in ("wipe", "wipeconfirm"):
        b.check(
            admin(i.user),
            "Для сброса задайте свой OWNER_ID в .env и перезапустите бота.",
        )
        b.check(not s.get("radio"), "Сначала завершите /comms_lock.")
        b.check(admin(i.user), "Только Лидер или владелец сервера")
        plan = s.get("rebuild", None)
        if plan is None:
            plan = inventory(s, g)
        if mode == "wipe":
            code = secrets.token_hex(3).upper()
            pending[(g.id, i.user.id)] = (time.time() + 30, code, plan.copy())
            return await i.followup.send(
                f"**Полная переустановка • {len(plan)} объектов**\nБудут безвозвратно удалены перечисленные каналы с перепиской, категории, роли и назначения. Обнулятся прогресс, дела и конфигурация. Канал мейн сохранится. Баны Discord не снимаются. Копия базы не восстанавливает сообщения.\nВведите СБРОС {code} в течение 30 секунд.",
                ephemeral=True,
                view=b.buttons("wipeconfirm." + code + "|Продолжить сброс"),
                file=d.File(
                    io.BytesIO(
                        ("\n".join(f"{a} {v} {n}" for a, v, n in plan)).encode(
                            "utf-8-sig"
                        )
                    ),
                    filename="reset.txt",
                ),
            )
        exp, code, old = pending.pop((g.id, i.user.id), (0, "", None))
        b.check(
            time.time() < exp
            and old == plan
            and args[0] == code
            and x[0] == "СБРОС " + code,
            "Подтверждение устарело или состав объектов изменился.",
        )
        b.check(
            not any(
                z.get("active") and z.get("kind") in ("tempban", "voicemute")
                for z in s.get("discipline", {}).values()
            ),
            "Сначала завершите временные баны и голосовые муты.",
        )
    else:
        b.check("rebuild" not in s, "Продолжите сброс через /reinstall")
    b.check(
        not b.creating and not b.core74.working and not b.mod74.gate.locked(),
        "Завершаются другие операции. Повторите позже.",
    )
    b.busy = True
    try:
        folder = backup(b, g)
        if mode == "wipeconfirm":
            await b.reply(
                i,
                "Резервная копия "
                + folder
                + ". Начинаю переустановку. При обрыве повторите /reinstall.",
            )
            await reset(b, g, plan)
        await setup(g, b.db)
        from .cogs import operations as bunker

        await bunker.arrange(b, g)
        await reconcile(b, g)
        main = channel(g, s, "мейн")
        if mode == "wipeconfirm" and main and not main.category:
            await main.edit(
                category=g.get_channel(s["cats"]["УВЕДОМЛЕНИЯ"]), sync_permissions=False
            )
        s["ready"] = True
        b.roster(g)
        b.db.save()
        b._scanned.clear()
        for name, card, buttons in b.panels(g):
            await b.publish(b.chan(g, name), name, card, buttons)
        await b.events76.report(b, g)
        b.journal.emit(
            "actions",
            "БУНКЕР установлен" if mode == "wipeconfirm" else "Структура обновлена",
            str(i.user),
            f"Ролей {len(s['roles'])} • каналов {len(s['channels'])}",
        )
        if mode != "wipeconfirm":
            await b.reply(
                i, "Структура обновлена. Резервная копия " + folder + " • /logcheck"
            )
    finally:
        b.busy = False


def fingerprint():
    import hashlib

    return [
        (p.name, hashlib.sha256(p.read_bytes()).hexdigest())
        for p in sorted(Path(__file__).parent.glob("*.py"))
    ]


loaded = fingerprint()


async def restart(b, i):
    b.check(
        admin(i.user),
        "Перезапуск после замены файлов доступен владельцу.",
    )
    b.check(
        not b.busy and not b.core74.working and not b.creating,
        "Есть активные операции, попробуйте позже.",
    )
    b.busy = True
    try:
        path = backup(b, i.guild)
        before = fingerprint()
        proc = await asyncio.create_subprocess_exec(
            b.sys.executable,
            "-X",
            "utf8",
            "-B",
            "test_bot.py",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        b.check(
            await proc.wait() == 0 and before == fingerprint(),
            "Не пройдена проверка. Запустите CHECK.bat.",
        )
        b.s["apply74"] = i.user.id
        b.db.save()
        await b.reply(
            i, "Проверки пройдены. Перезапускаюсь и применяю изменения. Копия " + path
        )
        b.restarting = True
        await b.bot.close()
    finally:
        if not b.restarting:
            b.busy = False


async def resume(b, g):
    from types import SimpleNamespace

    async def send(text, **kw):
        c = b.chan(g, "управление")
        if c:
            await c.send(text, allowed_mentions=d.AllowedMentions.none())

    uid = b.s.pop("apply74")
    b.db.save()
    actor = g.get_member(uid)
    if not actor or not admin(actor):
        return
    try:
        await execute(
            b,
            SimpleNamespace(user=actor, guild=g, followup=SimpleNamespace(send=send)),
        )
    except Exception:
        b.logging.exception("Не удалось применить файлы после обновления")
        await send("Повторите /setup после проверки data/errors.log.")
