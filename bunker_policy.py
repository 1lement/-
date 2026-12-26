"""Live Discord permissions shared by the directory and management requests."""
import os
import re
from aiohttp import web
import bunker_access as licenses
from bunker_roles import admin
from bunker_config import require


def superuser(uid):
    return str(uid) in re.split(r"[\s,]+", os.getenv("SUPERADMIN_IDS", ""))


def manager(g, uid):
    if g.owner_id == uid or superuser(uid):
        return True
    member = g.get_member(uid)
    return bool(member and (member.guild_permissions.administrator or member.guild_permissions.manage_guild))


def snow(value):
    require(isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,19}", value)
            and int(value) < 2**64, "Некорректный ID Discord.")
    return int(value)


def scope(host, account, bound, uid, data):
    gid = snow(data.get("gid"))
    g, b = host.get_guild(gid), host.apps.get(gid)
    if not g or not b or not licenses.allowed(gid):
        raise web.HTTPForbidden()
    if not account:
        if g is not bound or not admin(b,g,uid):
            raise web.HTTPForbidden()
    elif not superuser(uid) and not any(int(n) == gid for n, _, _ in account["guilds"]):
        raise web.HTTPForbidden()
    if not admin(b,g,uid) and not manager(g, uid):
        raise web.HTTPForbidden()
    if g.unavailable or not g.me or b.bot.get_guild(gid) is not g:
        raise web.HTTPServiceUnavailable()
    return Context(b, g, uid)


class Context:
    def __init__(self, b, g, uid):
        self.b, self.g, self.uid = b, g, uid
        self.reason = f"BUNKER Web · {uid}"

    @property
    def actor(self):
        return self.g.get_member(self.uid)

    @property
    def owner(self):
        return admin(self.b,self.g,self.uid) or superuser(self.uid)

    def can(self, perm, ch=None):
        def has(m):
            return bool(m and getattr(ch.permissions_for(m) if ch else m.guild_permissions, perm))
        return has(self.g.me) and (self.owner or has(self.actor))

    def need(self, perm, ch=None):
        require(self.can(perm, ch), f"Недостаточно прав у вас или бота · {perm}.")

    def below(self, role):
        return role < self.g.me.top_role and (self.owner or bool(self.actor and role < self.actor.top_role))

    def manageable(self, m):
        return m.id not in (self.uid, self.g.owner_id, self.g.me.id) and self.below(m.top_role)

    def target(self, mid):
        member = self.g.get_member(snow(mid))
        require(member and self.manageable(member), "Участник недоступен. Проверьте владельца и иерархию ролей.")
        return member

    def assignable(self, role, *, overwrite=False):
        if role.managed or not self.below(role) or (role.is_default() and not overwrite):
            return False
        return self.owner or (self.actor and role.permissions <= self.actor.guild_permissions)

    def role(self, rid, *, overwrite=False):
        self.need("manage_roles")
        role = self.g.get_role(snow(rid))
        require(role and self.assignable(role, overwrite=overwrite), "Эта роль защищена или выше доступной позиции.")
        return role

    def channel(self, cid, *kinds):
        ch = self.g.get_channel(snow(cid))
        require(ch and str(ch.type) in kinds, "Канал не найден или не подходит по типу.")
        self.need("view_channel", ch)
        return ch
