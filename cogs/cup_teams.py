"""Opt-in captain groups during registration; only accepted invitations count."""


def group_of(c, uid):
    return next((captain for captain, roster in c.get("draftTeams", {}).items()
                 if uid in roster), None)


def leave(c, uid):
    groups = c.get("draftTeams", {})
    invites = c.get("invites", {})
    captain = group_of(c, uid)
    if captain == uid:
        groups.pop(uid, None)
    elif captain:
        groups[captain].remove(uid)
    for target, sender in list(invites.items()):
        if target == uid or sender == uid:
            invites.pop(target)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def create(c, uid):
    require(not group_of(c, uid), "Вы уже состоите в команде.")
    c.setdefault("draftTeams", {})[uid] = [uid]
    c.get("invites", {}).pop(uid, None)


def invite(c, captain, target):
    group = c.get("draftTeams", {}).get(captain)
    require(group and captain in c["players"], "Создайте свою команду.")
    require(target in c["players"] and not group_of(c, target),
            "Игрок больше не свободен или не зарегистрирован.")
    pending = c.setdefault("invites", {})
    require(target not in pending, "У игрока уже есть приглашение.")
    require(len(group) + sum(v == captain for v in pending.values()) < c["teamSize"],
            "В составе нет свободных мест. Отмените лишние приглашения.")
    pending[target] = captain


def respond(c, target, captain, accept):
    pending = c.get("invites", {})
    require(pending.get(target) == captain, "Приглашение больше не действует.")
    if accept:
        group = c.get("draftTeams", {}).get(captain)
        require(group and len(group) < c["teamSize"] and captain in c["players"]
                and target in c["players"] and not group_of(c, target),
                "Команда или свободное место больше недоступны.")
        group.append(target)
    pending.pop(target)


def withdraw(c, captain, target):
    require(c.get("invites", {}).get(target) == captain, "Приглашение больше не действует.")
    c["invites"].pop(target)
