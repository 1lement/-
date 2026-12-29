"""Adapter between a signed-in Discord member and the guild's own Store."""
import time
from types import SimpleNamespace
from core import progress

OPS = {"start", "claim", "thanks", "skin", "frame", "title", "pin"}


def member(b, g, u):
    if not u.isdecimal() or len(u) > 20:
        raise ValueError("Участник не найден.")
    m = g.get_member(int(u))
    if (not m or getattr(m, "bot", False) or getattr(m, "guild", g).id != g.id
            or not b.has(b.s, m, b.base) or u in b.s.get("quarantine", {})):
        raise ValueError("Профиль доступен действующему составу клана.")
    b.bunker.checklist(b.s, u)
    return m


def permissions(b, g, u, key):
    if (b.s.get("guild") != g.id or not b.s.get("ready") or getattr(g, "unavailable", False)
            or not b.running04("progress")):
        raise ValueError("Раздел профилей недоступен.")
    i = SimpleNamespace(guild=g, user=member(b, g, u))
    b.bunker.guard(b, i, key)
    b.community.guard(b, i, key)
    b.access8.authorize(b.s, i, key)
    return i.user


def peers(b, g):
    def name(u):
        try:
            return member(b, g, u).display_name
        except ValueError:
            return None
    return name


def snapshot(b, g, u):
    m = permissions(b, g, u, "me")
    data = progress.snapshot(b.s, u, int(time.time()), {str(r.id) for r in m.roles}, peers(b, g))
    for key in ("equip", "log"):
        try:
            permissions(b, g, u, key)
            if key == "equip":
                permissions(b, g, u, "shop")
                permissions(b, g, u, "preview")
            data[key] = True
        except ValueError:
            data[key] = False
    if not data["log"]:
        data.update(wallet=[], legacy=[])
    if not data["equip"]:
        data["themes"] = []
    data["avatar"] = str(getattr(getattr(m, "display_avatar", None), "url", ""))
    return data


def commit(b, g, u, op, choice, rev, today):
    if not isinstance(op, str) or op not in OPS:
        raise ValueError("Неизвестное действие.")
    if b.busy or "rebuild" in b.s or b.lock.locked():
        raise ValueError("Обслуживание сервера. Повторите позже.")
    m = permissions(b, g, u, "me")
    if op == "skin":
        permissions(b, g, u, "equip")
        permissions(b, g, u, "shop")
        permissions(b, g, u, "preview")
    progress.apply(b.db, u, op, choice, rev, today, int(time.time()),
                   {str(r.id) for r in m.roles}, peers(b, g))


def web_view(b, g, uid, data):
    """The owner always comes from the session, never from a posted user id."""
    from aiohttp import web
    u = str(uid)
    if "op" in data:
        if set(data) != {"gid", "op", "choice", "rev", "today"}:
            raise web.HTTPBadRequest(text="Проверьте параметры действия.")
        try:
            permissions(b, g, u, "me")
        except ValueError as exc:
            raise web.HTTPForbidden(text=str(exc)) from exc
        try:
            commit(b, g, u, data["op"], data["choice"], data["rev"], data["today"])
        except ValueError as exc:
            raise web.HTTPConflict(text=str(exc)) from exc
    try:
        return snapshot(b, g, u)
    except ValueError:
        # Keep the older account summary and DM preferences for guests.
        return None
