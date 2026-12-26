"""Paged guild directory and restricted, auditable moderation."""
from datetime import timedelta
import re
import discord as d
from bunker_config import require, number, string
from bunker_policy import snow


def listing(ctx, data):
    query = data.get("q", "")
    require(isinstance(query, str) and len(query) <= 100)
    query = query.strip().casefold()
    role = snow(data["role"]) if data.get("role") else None
    start = number(data.get("start", 0), 0, 10**7)
    size = number(data.get("size", 40), 1, 60)
    online = ctx.b.bot.intents.presences
    rows, total = [], 0
    for m in ctx.g.members:
        if query and query not in f"{m.display_name} {m.name} {m.id}".casefold():
            continue
        if role and not m.get_role(role):
            continue
        total += 1
        if total <= start or len(rows) >= size:
            continue
        v = m.voice
        ch = v.channel if v and v.channel and ctx.can("view_channel", v.channel) else None
        rows.append(dict(id=str(m.id), name=m.display_name, nick=m.nick or "", user=m.name,
                         avatar=str(m.display_avatar.with_size(64)), bot=m.bot,
                         roles=[str(r.id) for r in m.roles if not r.is_default()],
                         status=str(m.status) if online else "unknown", voice=ch.name if ch else "",
                         mute=bool(ch and v.mute), deaf=bool(ch and v.deaf), timeout=m.is_timed_out(),
                         editable=ctx.manageable(m)))
    return dict(members=rows, total=total)


def tagged(tag, name):
    require(isinstance(tag, str) and re.fullmatch(r"[\w.-]{1,12}", tag),
            "Тег должен содержать 1–12 букв, цифр или знаков _ . -")
    base = re.sub(r"^\s*\[[^\]\r\n]{1,20}\]\s*", "", name).strip()
    require(base and len(base) + len(tag) + 3 <= 32, "Ник с тегом превышает 32 символа или пуст.")
    return f"[{tag}] {base}"


async def bulk(ctx, data):
    ids, tag = data.get("ids"), data.get("tag")
    require(isinstance(ids, list) and 1 <= len(ids) <= 25, "Выберите до 25 участников за раз.")
    require(len({snow(i) for i in ids}) == len(ids))
    ctx.need("manage_nicknames")
    # Validate the whole selection before making the first API call.
    names = [(i, tagged(tag, ctx.target(i).display_name)) for i in ids]
    failed = []
    for mid, nick in names:
        ctx.need("manage_nicknames")
        m = ctx.target(mid)
        try:
            if nick != m.display_name:
                await m.edit(nick=nick, reason=ctx.reason)
        except d.HTTPException:
            failed.append(mid)
    return dict(changed=len(names)-len(failed), failed=failed)


async def moderate(ctx, data):
    op = data["op"]
    if op == "tag":
        return await bulk(ctx, data)
    m = ctx.target(data.get("member"))
    reason = ctx.reason
    if op == "nick":
        ctx.need("manage_nicknames")
        value = data.get("nick")
        require(isinstance(value, str) and len(value.strip()) <= 32, "Максимум 32 символа.")
        await m.edit(nick=value.strip() or None, reason=reason)
    elif op == "member-role":
        role = ctx.role(data.get("role"))
        require(type(data.get("add")) is bool)
        if data["add"] and ctx.uid != ctx.g.owner_id:
            require(ctx.actor and role.permissions <= ctx.actor.guild_permissions,
                    "Эта роль даёт дополнительные полномочия Discord.")
        await (m.add_roles if data["add"] else m.remove_roles)(role, reason=reason)
    elif op == "timeout":
        ctx.need("moderate_members")
        require(not m.guild_permissions.administrator and not m.bot, "Тайм-аут недоступен.")
        minutes = number(data.get("minutes"), 0, 40320)
        await m.timeout(timedelta(minutes=minutes) if minutes else None, reason=reason)
    elif op in ("kick", "ban"):
        require(data.get("confirm") == str(m.id), "Подтвердите действие.")
        ctx.need(op + "_members")
        if op == "kick":
            await m.kick(reason=reason)
        else:
            await m.ban(delete_message_seconds=0, reason=reason)
    elif op in ("move", "mute", "deafen"):
        require(m.voice and m.voice.channel, "Участник уже покинул голосовой канал.")
        ch = m.voice.channel
        ctx.need("view_channel", ch)
        ctx.need(op + "_members", ch)
        if op == "move":
            dest = ctx.channel(data.get("channel"), "voice")
            ctx.need("move_members", dest)
            ctx.need("connect", dest)
            await m.move_to(dest, reason=reason)
        else:
            require(type(data.get("value")) is bool)
            await m.edit(reason=reason, **{op: data["value"]})
    else:
        require(False, "Неизвестная операция.")
    return {"ok": True}
