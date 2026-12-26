"""Scoped Discord channel and role operations. Never replace unrelated bits."""
import re
import discord as d
from bunker_config import require, number, string

BASIC = ("view_channel", "send_messages", "read_message_history", "embed_links",
         "attach_files", "add_reactions", "use_application_commands", "connect",
         "speak", "stream", "use_voice_activation", "change_nickname", "create_instant_invite")
OVERWRITES = tuple(k for k in BASIC if k != "change_nickname") + ("manage_messages", "move_members", "mute_members")
KINDS = ("text", "voice", "category")


def protected(ctx, ch):
    s = ctx.b.s
    return (any(ch.id in s.get(k, {}).values() for k in ("channels", "cats"))
            or str(ch.id) == s.get("voice_ai", {}).get("channel")
            or bool(getattr(ch, "channels", [])))


def index(ctx):
    g = ctx.g
    roles, channels = [], []
    for r in reversed(g.roles):
        roles.append(dict(id=str(r.id), name=r.name, color=f"#{r.colour.value:06x}",
                          hoist=r.hoist, everyone=r.is_default(),
                          edit=ctx.can("manage_roles") and bool(ctx.assignable(r)),
                          overwrite=ctx.can("manage_roles") and bool(ctx.assignable(r, overwrite=True)),
                          permissions=[k for k in BASIC if getattr(r.permissions, k)]))
    for ch in sorted(g.channels, key=lambda x: (x.position, x.id)):
        if str(ch.type) not in (*KINDS, "news") or not ctx.can("view_channel", ch):
            continue
        channels.append(dict(id=str(ch.id), name=ch.name, type=str(ch.type),
                             parent=str(ch.category_id or ""), protected=protected(ctx, ch)))
    return dict(guild=g.name, roles=roles, channels=channels, basic=BASIC, overrides=OVERWRITES,
                assistantEdit=ctx.owner or ctx.actor.guild_permissions.administrator,
                permissions=[k for k in ("manage_channels", "manage_roles", "manage_nicknames",
                             "moderate_members", "kick_members", "ban_members", "mute_members",
                             "deafen_members", "move_members") if ctx.can(k)])


def detail(ctx, data):
    ch = ctx.channel(data.get("channel"), *KINDS, "news")
    result = dict(name=ch.name, topic=getattr(ch, "topic", "") or "",
                  slow=getattr(ch, "slowmode_delay", 0), limit=getattr(ch, "user_limit", 0))
    if data.get("role"):
        role = ctx.role(data["role"], overwrite=True)
        ow = ch.overwrites_for(role)
        result["values"] = {key: getattr(ow, key) for key in OVERWRITES}
    return result


async def override(ctx, data):
    ch = ctx.channel(data.get("channel"), *KINDS, "news")
    ctx.need("manage_roles", ch)
    role = ctx.role(data.get("role"), overwrite=True)
    values = data.get("values")
    require(isinstance(values, dict) and values and values.keys() <= set(OVERWRITES))
    ow = ch.overwrites_for(role)
    for k, v in values.items():
        require(type(v) is bool or v is None)
        if getattr(ow, k) != v:
            ctx.need(k, ch)
            setattr(ow, k, v)
    await ch.set_permissions(role, overwrite=None if ow.is_empty() else ow, reason=ctx.reason)
    return {"ok": True}


async def channel(ctx, data):
    create = data["op"] == "channel-create"
    ch = None if create else ctx.channel(data.get("channel"), *KINDS, "news")
    ctx.need("manage_channels", ch)
    if data["op"] == "channel-delete":
        require(not protected(ctx, ch), "Сначала переназначьте привязку или освободите категорию.")
        require(data.get("confirm") == str(ch.id), "Подтвердите удаление канала.")
        await ch.delete(reason=ctx.reason)
        return {"ok": True}
    kind = data.get("type") if create else str(ch.type)
    require(kind in (KINDS if create else (*KINDS, "news")))
    fields = dict(name=string(data.get("name"), 100), reason=ctx.reason)
    if kind in ("text", "news"):
        topic = data.get("topic", "")
        require(isinstance(topic, str) and len(topic) <= 1024)
        fields.update(topic=topic or None, slowmode_delay=number(data.get("slow", 0), 0, 21600))
    if kind == "voice":
        fields.update(user_limit=number(data.get("limit", 0), 0, 99))
    if create:
        if kind != "category" and data.get("parent"):
            category = ctx.channel(data["parent"], "category")
            ctx.need("manage_channels", category)
            fields["category"] = category
        method = dict(category=ctx.g.create_category, text=ctx.g.create_text_channel,
                      voice=ctx.g.create_voice_channel)[kind]
        saved = await method(**fields)
    else:
        saved = await ch.edit(**fields)
    return {"id": str((saved or ch).id)}


async def role(ctx, data):
    ctx.need("manage_roles")
    current = ctx.role(data["role"]) if data.get("role") else None
    color, hoist = data.get("color"), data.get("hoist")
    require(isinstance(color, str) and re.fullmatch(r"#[a-fA-F0-9]{6}", color))
    require(type(hoist) is bool)
    perms = d.Permissions(current.permissions.value if current else 0)
    keys = data.get("permissions")
    require(isinstance(keys, list) and all(k in BASIC for k in keys))
    for key in BASIC:
        if getattr(perms, key) != (key in keys):
            ctx.need(key)
            setattr(perms, key, key in keys)
    method = current.edit if current else ctx.g.create_role
    saved = await method(name=string(data.get("name"), 100), colour=d.Colour(int(color[1:], 16)),
                         hoist=hoist, permissions=perms, reason=ctx.reason)
    return {"id": str(saved.id)}
