import render_budget
from bunker_roles import union as bound_roles
"""Private, guild-scoped cards. Only new announcements create recipient lists."""

import asyncio
import io
import logging
import time
from datetime import datetime
import discord as d
from ..cogs import art
from .engine import MSK
from ..cogs.onboarding import enabled

jobs = {}
pace = asyncio.Lock()
styles = {
    "join": (0, "ДОБРО ПОЖАЛОВАТЬ", 0x84CC16),
    "leave": (8, "ДО НОВОЙ ВСТРЕЧИ", 0xD6A251),
    "level": (5, "ВАШ НОВЫЙ УРОВЕНЬ", 0xD6A251),
    "event": (1, "ВЫЗОВ ШТАБА", 0xCD412B),
    "alarm": (2, "ЗАЩИТА БАЗЫ", 0xCD412B),
}


async def image(kind, lines, level=0):
    model, head, _ = styles[kind]
    try:
        return await render_budget.render(art.render, model, head, lines, level, winter=True)
    except Exception:
        logging.exception("ЛС без GIF • %s", kind)
        return None


async def send(g, m, kind, body, pic, view=None):
    if not m or not hasattr(m, "send") or getattr(m, "bot", False):
        return "skip"
    try:
        _, title, color = styles[kind]
        card = d.Embed(title=title, description=body[:4000], color=color)
        card.set_author(name="БУНКЕР  /  " + str(getattr(g, "name", "Клан"))[:120])
        card.set_footer(
            text="Личное уведомление • " + datetime.now(MSK).strftime("%d.%m %H:%M МСК")
        )
        kw = dict(embed=card, allowed_mentions=d.AllowedMentions.none())
        if view is not None:
            kw["view"] = view
        if pic:
            card.set_image(url="attachment://signal.gif")
            try:
                await m.send(file=d.File(io.BytesIO(pic), filename="signal.gif"), **kw)
                return "sent"
            except d.HTTPException as exc:
                if exc.status not in (400, 413):
                    raise
                card.set_image(url=None)
        await m.send(**kw)
        return "sent"
    except d.Forbidden:
        return "blocked"
    except Exception:
        logging.exception("Не доставлено ЛС %s • %s", kind, m.id)
        return "failed"


async def greeting(g, m, leaving, extra, links, test):
    if not hasattr(m, "send"):
        return
    kind = "leave" if leaving else "join"
    line = "Спасибо за время вместе!" if leaving else "Первый шаг  /  откройте устав"
    pic = await image(
        kind, [m.display_name, line, extra, str(getattr(g, "name", "Клан"))]
    )
    text = ("**ТЕСТ** • " if test else "") + f"<@{m.id}>, "
    text += (
        "спасибо за время в клане. До встречи!"
        if leaving
        else "добро пожаловать! Изучите устав и отправьте заявку через кнопку ниже."
    )
    await send(g, m, kind, text, pic, links)


async def level(g, m, card, test=False):
    if not m or not hasattr(m, "send"):
        return
    lines, n = card[2:4]
    pic = await image("level", lines, n)
    body = (
        ("**ТЕСТ • без начислений**\n" if test else "")
        + f"<@{m.id}>, уровень повышен!\n"
        + "\n".join(lines[1:])
    )
    await send(g, m, "level", body, pic)


def eligible(b, member):
    roles = bound_roles(b.s,["Основа","Рекрут"])
    return (
        member
        and not member.bot
        and any(role.id in roles for role in getattr(member, "roles", ()))
    )


def enqueue(b, g, key, e):
    if not e.get("mid") or "mail" not in e or e["closed"]:
        return
    if e["mail"] is None:
        e["mail"] = {
            uid: "pending"
            for uid in e["invited"]
            if eligible(b, g.get_member(int(uid)))
        }
        b.db.save()
    if "pending" in e["mail"].values() and key not in jobs:
        jobs[key] = asyncio.create_task(batch(b, g, key, e))
    if key in jobs or e.get("type") == "Антирейд":
        return
    now = time.time()
    for minutes in (30, 10, 5):
        due = e["start"] - minutes * 60
        if not (due <= now < min(due + 120, e["start"])) or e.get("created", 0) >= due:
            continue
        tag = str(minutes)
        groups = e.setdefault("reminder_dm", {})
        if tag not in groups:
            groups[tag] = {
                uid: "pending" for uid in e["mail"] if enabled(b.s, uid, tag)
            }
            b.db.save()
        if "pending" in groups[tag].values():
            jobs[key] = asyncio.create_task(batch(b, g, key, e, tag))
        break


async def batch(b, g, key, e, reminder=None):
    queue = e["reminder_dm"][reminder] if reminder else e["mail"]
    try:
        kind = "alarm" if e["type"] == "Антирейд" else "event"
        reason = e.get("reason") or "Защита мейн-базы"
        stamp = datetime.fromtimestamp(e["start"], MSK).strftime(
            "%d.%m.%Y  •  %H:%M МСК"
        )
        lines = [
            f"{e['type']}  /  №{key}",
            reason,
            stamp,
            "Голосовой канал  /  " + e.get("room", "База"),
            "Обязательный сбор" if e["must"] else "Без штрафов",
        ]
        if reminder:
            lines[0] = "Напоминание • " + lines[0]
        pic = await image(kind, lines)
        for uid, status in list(queue.items()):
            if status != "pending":
                continue
            async with pace:
                if (
                    b.s["events"].get(key) is not e
                    or e["closed"]
                    or e["cancel"]
                    or time.time() >= (e["start"] if reminder else e["end"])
                ):
                    return
                ch = b.chan(g, "сборы")
                if not ch or e.get("channel") != ch.id:
                    return
                m = g.get_member(int(uid))
                if (
                    not enabled(b.s, uid, kind)
                    or (reminder and not enabled(b.s, uid, reminder))
                    or not eligible(b, m)
                    or not ch.permissions_for(m).view_channel
                ):
                    queue[uid] = "skip"
                    b.db.save()
                    continue
                view = d.ui.View(timeout=None)
                view.add_item(
                    d.ui.Button(
                        label="Открыть сбор и ответить",
                        url=f"https://discord.com/channels/{g.id}/{ch.id}/{e['mid']}",
                    )
                )
                body = (
                    f"<@{uid}>, **{lines[0]}**\n{d.utils.escape_markdown(reason)}\n"
                    f"<t:{e['start']}:F> • <t:{e['start']}:R>\n{lines[3]}\n{lines[4]}"
                )
                queue[uid] = await send(g, m, kind, body, pic, view)
                b.db.save()
                await asyncio.sleep(1.2)
        results = list(queue.values())
        await b.log(
            g,
            f"Сбор №{key} • ЛС доставлено {results.count('sent')} • закрыто {results.count('blocked')} • пропущено {results.count('skip')} • ошибок {results.count('failed')}",
        )
    except Exception:
        logging.exception("Рассылка сбора %s", key)
    finally:
        jobs.pop(key, None)


async def trial_access(b, g):
    if b.s.get('safe_install'):
        return
    ch = b.chan(g, "сборы")
    role = g.get_role(b.s["roles"].get("Рекрут", 0))
    if (
        not ch
        or not role
        or role == g.default_role
        or ch.category_id != b.s["cats"].get("УВЕДОМЛЕНИЯ")
    ):
        return
    pair = [ch.id, role.id]
    if b.s.get("mail_access") == pair:
        return
    ow = ch.overwrites_for(role)
    if ow.view_channel is None and ow.read_message_history is not False:
        ow.view_channel = True
        ow.read_message_history = True
        ow.send_messages = False
        await ch.set_permissions(
            role, overwrite=ow, reason="БУНКЕР • участие Трайала в сборах"
        )
    b.s["mail_access"] = pair
    b.db.save()
