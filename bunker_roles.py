"""Role membership is read live. Only the legacy scalar is used for automatic grants."""
from aiohttp import web

TECH = "Тех. администратор"
WEB_SCOPES = ("map","people","analytics","interviews","leave")
ALIASES = {"Фармила": "Фермер / Крафтер", "Фермер/Крафтер": "Фермер / Крафтер",
           "Электрик/Трубач": "Электрик / Трубач"}


def ids(s, key):
    key = ALIASES.get(key, key)
    primary = s.get("roles", {})
    extra = s.get("role_links", {})
    values = set()
    for k in (key, *(old for old, new in ALIASES.items() if new == key)):
        for value in (primary.get(k), *extra.get(k, ())):
            if type(value) is int and value > 0 and value != s.get("guild"):
                values.add(value)
    return values


def union(s, keys):
    return set().union(*(ids(s, key) for key in keys))


def matches(s, member, keys):
    if not member or getattr(member, "bot", False):
        return False
    guild = getattr(member, "guild", None)
    if guild and s.get("guild") and guild.id != s["guild"]:
        return False
    allowed = union(s, keys) - set(s.get("missing_role_ids", ()))
    return any(r.id in allowed and not getattr(r, "managed", False)
               for r in getattr(member, "roles", ()))


def technician(s, member):
    return bool(s.get("guild") and getattr(getattr(member, "guild", None), "id", None) == s["guild"]
                and matches(s, member, (TECH,)))


def admin(b, g, uid):
    if not g or uid is None:
        return False
    s = getattr(b, "s", {})
    if s.get("guild") and g.id != s["guild"]:
        return False
    if g.owner_id == uid:
        return True
    if not b or not s.get("guild") or getattr(g, "unavailable", False):
        return False
    member = g.get_member(uid)
    return bool(member and member.id == uid and technician(s, member))


def manages(host, g, uid):
    return bool(g and admin(getattr(host, "apps", {}).get(g.id), g, uid))


def decision(s, member, action):
    """None uses the standard policy. Explicit lists replace the action's role gate."""
    matrix = s.get("action_roles", {})
    if action not in matrix:
        return None
    guild = getattr(member, "guild", None)
    if not guild or guild.id != s.get("guild") or getattr(member, "bot", False):
        return False
    if member.id == guild.owner_id or technician(s, member):
        return True
    return matches(s, member, matrix[action])


def catalog(ac):
    keys = ac.LEAD | ac.STAFF | ac.BASIC | set(
        "handbook postguide extroles setexternal incident warnreason review reviewitem refuse refuseok "
        "staffhelp undo9 full_setup maintenance black9 unblack9 season9 restore9 comms_lock activity "
        "limits9 inactive9 steam9 squad ready9 position9 stats9 vault9 support apply guest guestyes "
        "guestvoice idea report anon wipe_ready".split())
    return {**{k: ac.required(k) for k in sorted(keys)}, **{"web."+k:2 for k in WEB_SCOPES}}


def matrix_patch(value, keys, actions):
    if not isinstance(value, dict) or not value.keys() <= actions.keys():
        raise web.HTTPBadRequest(text="Неизвестное действие.")
    for roles in value.values():
        if (not isinstance(roles, list) or not all(isinstance(k, str) and k in keys and k != TECH for k in roles)
                or len(roles) != len(set(roles))):
            raise web.HTTPBadRequest(text="Проверьте роли в матрице.")
    return {"action_roles": value}


def binding_patch(b, g, changes, keys):
    """Validate all assignments together. Never promote a secondary role implicitly."""
    s = b.s
    primary = dict(s.get("roles", {}))
    extra = dict(s.get("role_links", {}))
    preserved = set(s.get("preserved", ()))
    if not isinstance(changes, dict) or not changes or not changes.keys() <= set(keys):
        raise web.HTTPBadRequest(text="Неизвестная роль BUNKER.")
    for key, row in changes.items():
        if isinstance(row, str):
            row = {"primary": row, "extra": [str(v) for v in extra.get(key, ()) if str(v) != row]}
        if (not isinstance(row, dict) or set(row) != {"primary","extra"}
                or not isinstance(row["primary"], str) or not isinstance(row["extra"], list)
                or (key == "Гость" and row["extra"])):
            raise web.HTTPBadRequest(text="Проверьте формат привязок.")
        values = ([row["primary"]] if row["primary"] else []) + row["extra"]
        if not all(isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<=20
                   and not v.startswith("0") and int(v)<2**64 for v in values) or len(values)!=len(set(values)):
            raise web.HTTPBadRequest(text="Повтор или неверный ID роли.")
        for raw in values:
            rid = int(raw)
            if rid in (s.get("cup_title_id"),(s.get("cup") or {}).get("temp_role"),*s.get("cup_tier_ids",{}).values()):
                raise web.HTTPBadRequest(text="Турнирные роли зарезервированы для соревнований.")
            role = g.get_role(rid)
            if not role or rid == g.id or role.managed or role == g.default_role or getattr(role,"guild",g).id != g.id:
                raise web.HTTPBadRequest(text="Недоступная или служебная роль.")
            preserved.add(rid)
        for old, canonical in ALIASES.items():
            if canonical == key:
                primary.pop(old, None)
                extra.pop(old, None)
        if row["primary"]:
            primary[key] = int(row["primary"])
        else:
            primary.pop(key, None)
        extra[key] = [int(v) for v in row["extra"]]
    proposed = dict(s, roles=primary, role_links=extra)
    for key in changes:
        if key in primary:
            try:
                b.console8.verify_target(b,g,"roles",key,primary[key],bindings=proposed)
            except ValueError as exc:
                raise web.HTTPBadRequest(text=str(exc))
        other = {ALIASES.get(k,k) for k in set(primary)|set(extra)} - {key}
        if ids(proposed,key) & (union(proposed,other) | set(s.get("external_roles",()))):
            raise web.HTTPBadRequest(text="Роль уже привязана к другой функции.")
    if "Гость" in changes and "Гость" not in primary and s.get("guest73"):
        raise web.HTTPBadRequest(text="Сначала отключите гостевой режим или назначьте другую роль.")
    return {"roles":primary,"role_links":extra,"preserved":sorted(preserved),
            "role_attention":sorted(set(s.get("role_attention",[]))-set(changes))}


def refresh(b, g, removed=None):
    """Use guild cache, never role names. Keep missing assignments visible until corrected."""
    s = b.s
    if g.id != s.get("guild") or getattr(g,"unavailable",False):
        return
    changes = {}
    primary = s.get("roles", {})
    extra = s.get("role_links", {})
    if removed is not None:
        keys = [k for k in set(primary)|set(extra) if removed in ids(s,k)]
        if keys:
            changes["roles"] = {k:v for k,v in primary.items() if v != removed}
            changes["role_links"] = {k:[v for v in vals if v != removed] for k,vals in extra.items()}
            changes["role_attention"] = sorted(set(s.get("role_attention",[])) | set(keys))
            if "Гость" in keys:
                changes["guest73"] = False
    proposed = dict(s, **changes)
    absent = sorted(v for v in union(proposed, set(primary)|set(extra)) if g.get_role(v) is None)
    if absent != s.get("missing_role_ids", []):
        changes["missing_role_ids"] = absent
    if changes:
        old = s.copy()
        s.update(changes)
        s["rev8"] = s.get("rev8",0)+1
        try:
            b.db.save()
        except Exception:
            s.clear()
            s.update(old)
            raise
    b.roster(g)
    signature = (s.get("rev8",0),tuple(absent))
    if getattr(b,"_permission_revision",None)==signature:
        return
    b._permission_revision=signature
    for ticket in b.support.tickets(b).values():
        if ticket["state"] < 7:
            ticket["dirty"] = True
