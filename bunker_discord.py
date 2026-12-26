"""POST /api/discord. Session, origin and rate limiting live in bunker_web."""
import asyncio
import re
import time
import discord as d
from aiohttp import web
import bunker_roster as roster
import bunker_structure as structure
from bunker_config import require, string
from bunker_policy import scope, snow


def message_id(value, gid, cid):
    require(isinstance(value, str))
    link = re.fullmatch(r"https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/channels/(\d+)/(\d+)/(\d+)/?", value.strip())
    if not link:
        return snow(value.strip())
    require(link.groups()[:2] == (str(gid), str(cid)), "Ссылка относится к другому серверу или каналу.")
    return snow(link[3])


async def embed(ctx, data):
    from bunker_web import announcement_fields
    ch = ctx.channel(data.get("channel"), "text", "news")
    msg = None
    if data["op"] in ("embed-load", "embed-edit"):
        ctx.need("read_message_history", ch)
        mid = message_id(data.get("message"), ctx.g.id, ch.id)
        msg = await ch.fetch_message(mid)
        panels = ctx.b.s.get("panels", {}).values()
        require(msg.author.id == ctx.g.me.id and not msg.webhook_id, "Редактировать можно только сообщения этого бота.")
        require(not msg.pinned and not msg.components and not any(str(p.get("id")) == str(mid) for p in panels),
                "Закреплённые сообщения и панели управления защищены.")
        require(len(msg.embeds) <= 1, "В сообщении несколько карточек. Редактирование отменено.")
        if data["op"] == "embed-load":
            card = msg.embeds[0].to_dict() if msg.embeds else {}
            fields = card.get("fields", [])
            for f in fields:
                f.setdefault("inline", False)
            announcement_fields(fields)
            require(len(card.get("title", "")) <= 120 and len(card.get("description", "")) <= 2000,
                    "Слишком длинная карточка для этого редактора.")
            return dict(message=str(mid), title=card.get("title", ""), body=card.get("description", ""),
                        content=msg.content, plain=not msg.embeds,
                        color=f"#{card.get('color', 0xCE422B):06x}", fields=fields,
                        version=str(msg.edited_at))
        require(data.get("version") == str(msg.edited_at), "Сообщение изменилось. Загрузите его заново.")
    ctx.need("send_messages", ch)
    options = dict(allowed_mentions=d.AllowedMentions.none())
    if msg and "content" in data:
        content = data["content"]
        require(isinstance(content, str) and len(content) <= 2000, "Текст сообщения длиннее 2000 символов.")
        if content != msg.content:
            options["content"] = content
    plain = bool(msg and not msg.embeds and not data.get("title") and not data.get("body") and not data.get("fields"))
    if plain:
        require(options.get("content", "").strip(), "Введите новый текст сообщения.")
    else:
        ctx.need("embed_links", ch)
        options["embed"] = make_card(data, msg, announcement_fields)
    require(time.monotonic() >= getattr(ctx.b, "next_announcement", 0), "Подождите 10 секунд перед публикацией.")
    ctx.b.next_announcement = time.monotonic() + 10
    send = msg.edit if msg else ch.send
    sent = await send(**options)
    return dict(message=str(sent.id), version=str(sent.edited_at), link=sent.jump_url, plain=plain)


def make_card(data, msg, announcement_fields):
    color = data.get("color")
    require(isinstance(color, str) and re.fullmatch("#[0-9A-Fa-f]{6}", color))
    card = msg.embeds[0].copy() if msg and msg.embeds else d.Embed()
    card.title = string(data.get("title"), 120)
    card.description = string(data.get("body"), 2000)
    card.colour = int(color[1:], 16)
    card.clear_fields()
    for f in announcement_fields(data.get("fields", [])):
        card.add_field(**f)
    require(len(card) <= 6000, "Превышен лимит текста карточки.")
    return card


async def handle(host, account, bound, uid, data):
    ctx = scope(host, account, bound, uid, data)
    b, g = ctx.b, ctx.g
    op = data.get("op")
    require(isinstance(op, str))
    if op == "index":
        return structure.index(ctx)
    if op == "members":
        return roster.listing(ctx, data)
    if op == "channel":
        return structure.detail(ctx, data)
    if op == "assistant":
        return b.voice_ai.snapshot(g)
    if b.busy or "rebuild" in b.s or b.lock.locked():
        raise web.HTTPConflict()
    try:
        if op in ("embed-load", "embed-send", "embed-edit"):
            result = await embed(ctx, data)
            if op == "embed-load":
                return result
        elif op == "overwrite":
            result = await structure.override(ctx, data)
        elif op in ("channel-create", "channel-edit", "channel-delete"):
            result = await structure.channel(ctx, data)
        elif op == "role-save":
            result = await structure.role(ctx, data)
        elif op in ("assistant-save", "assistant-test"):
            if not ctx.owner and not ctx.actor.guild_permissions.administrator:
                raise web.HTTPForbidden()
            result = await b.voice_ai.configure(g, data, uid)
        else:
            result = await roster.moderate(ctx, data)
    except d.Forbidden:
        raise web.HTTPBadRequest(text="Discord запретил действие. Проверьте права и иерархию ролей.")
    except d.NotFound:
        raise web.HTTPBadRequest(text="Discord не нашёл объект. Обновите список.")
    except d.HTTPException as exc:
        raise web.HTTPBadRequest(text=f"Discord отклонил запрос · код {exc.code}.")
    except (asyncio.TimeoutError, d.ClientException):
        raise web.HTTPBadGateway(text="Нет ответа Discord. Сначала проверьте состояние на сервере.")
    target = data.get("member") or data.get("channel") or data.get("role") or result.get("id") or ""
    if op == "tag":
        target = f"{result['changed']} из {len(data['ids'])} · " + ", ".join(data["ids"])
    b.health8.log(b, g, uid, "Discord · " + op, target)
    return result
