"""Tournament rules independent of Discord. The bracket holds entrants, never mixed IDs."""
import random

TIERS = {
    3: ("🥉 Бронзовый чемпион", 0xBC7640),
    5: ("🥈 Серебряный чемпион", 0xA9B6C5),
    10: ("🥇 Золотой чемпион", 0xEBB132),
    25: ("👑 Легенда арены", 0x9660DA),
}


def format_name(c):
    n = c.get("teamSize", 1)
    return f"{n}×{n} · BO{c.get('bestOf', 1)}"


def capacity(c):
    return c["size"] * c.get("teamSize", 1)


def members(c, key):
    return c.get("teams", {}).get(key, [key]) if key else []


def entrant(c, uid):
    if not c.get("teams"):
        return uid
    return next((k for k, roster in c["teams"].items() if uid in roster), None)


def names(c):
    if c.get("teams"):
        return {key: "Команда " + key[1:] for key in c["teams"]}
    return c["players"]


def draw(c, eligible):
    # JSON object order is not a registration queue. Retain the explicit order.
    order = c.get("order", list(c["players"]))
    ready = set(c.get("ready", []))
    pool = [uid for uid in order if uid in c["players"] and uid in eligible
            and (not c.get("checkin") or uid in ready)]
    n = c.get("teamSize", 1)
    count = min(len(pool) // n, c["size"])
    if n == 1:
        chosen = pool[:count]
        c["reserves"] = pool[count:]
        c["substitutes"] = [u for u in chosen if u not in order[:capacity(c)]]
        return chosen
    if count < 2:
        return []
    groups = []
    taken = set()
    if c.get("captainTeams"):
        for captain in order:
            group = c.get("draftTeams", {}).get(captain, [])
            if (len(group) == n and len(set(group)) == n
                    and all(u in pool and u not in taken for u in group)):
                groups.append(list(group))
                taken.update(group)
                if len(groups) == count:
                    break
    free = [u for u in pool if u not in taken]
    fill = free[:(count-len(groups))*n]
    random.SystemRandom().shuffle(fill)
    groups.extend(fill[i:i+n] for i in range(0,len(fill),n))
    chosen = taken.union(fill)
    c["reserves"] = [u for u in pool if u not in chosen]
    c["substitutes"] = [u for u in order if u in chosen and u not in order[:capacity(c)]]
    c["teams"] = {f"t{i+1}": group for i, group in enumerate(groups)}
    c.pop("invites", None)
    return list(c["teams"])


def bronze_pair(c):
    """Two actual semifinal losers; no bronze match for a bye or <4 entrants."""
    rounds = c.get("rounds", [])
    if not c.get("bronzeEnabled") or len(rounds) < 3 or not all(rounds[-2]):
        return []
    pair = []
    for j, winner in enumerate(rounds[-2]):
        semi = rounds[-3][j*2:j*2+2]
        if not all(semi):
            return []
        pair.append(next(u for u in semi if u != winner))
    return pair


def bronze_slot(c):
    return len(c["rounds"])-1, 0


def finish(c):
    if c["rounds"][-1][0] and (not bronze_pair(c) or c.get("bronzeWinner")):
        c["phase"] = "done"


def tier_config(s):
    """Stable tier IDs keep already-earned Discord roles intact."""
    settings = s.get("cup_tier_thresholds", {})
    return [(key, settings.get(str(key), key), title, color)
            for key, (title, color) in TIERS.items()]


def set_thresholds(s, values):
    if (not isinstance(values, dict) or set(values) != {str(k) for k in TIERS}
            or any(type(v) is not int or not 2 <= v <= 1000 for v in values.values())):
        raise ValueError("Укажите все четыре порога: от 2 до 1000 побед.")
    thresholds = [values[str(k)] for k in TIERS]
    if thresholds != sorted(set(thresholds)):
        raise ValueError("Пороги должны строго возрастать.")
    s["cup_tier_thresholds"] = dict(values)
    s["cup_tier_revision"] = s.get("cup_tier_revision", 0) + 1
    # Re-evaluate known champions without paying them again or removing titles.
    for uid, cup_id in s.get("cup_honours", {}).items():
        s.setdefault("cup_awards", {}).setdefault(uid, cup_id)
    s.pop("cup_award_retry", None)


def scores(c, a, j):
    return c.get("scores", {}).get(f"{a}.{j}", {})


def scoreline(c, a, j, pair):
    if c.get("bestOf", 1) == 1:
        return ""
    points = scores(c, a, j)
    return " · " + ":".join(str(points.get(k, 0)) for k in pair)


def record(c, a, j, key, actor, now, technical=False):
    target = c.get("bestOf", 1) // 2 + 1
    score = c.setdefault("scores", {}).setdefault(f"{a}.{j}", {})
    if not technical:
        score[key] = score.get(key, 0) + 1
    c.setdefault("history", []).append([a, j, key, actor, now])
    if technical or score.get(key, 0) >= target:
        if (a,j) == bronze_slot(c):
            c["bronzeWinner"] = key
        else:
            c["rounds"][a+1][j] = key
        finish(c)


def undo(c):
    a, j, key, *_ = c["history"][-1]
    bronze = (a,j) == bronze_slot(c)
    result = c.get("bronzeWinner") if bronze else c["rounds"][a+1][j]
    if result and result != key:
        raise ValueError("Невозможно отменить уже использованный результат.")
    if result and not bronze and a+2 < len(c["rounds"]):
        if c["rounds"][a+2][j//2] or any(scores(c,a+1,j//2).values()):
            raise ValueError("Невозможно отменить уже использованный результат.")
        if a == len(c["rounds"])-3 and (c.get("bronzeWinner") or any(scores(c,*bronze_slot(c)).values())):
            raise ValueError("Сначала отмените результат матча за бронзу.")
    token = f"{a}.{j}"
    score = scores(c, a, j)
    if not c.get("dq", {}).pop(token, None) and score.get(key):
        score[key] -= 1
    c["history"].pop()
    if result:
        if bronze:
            c.pop("bronzeWinner",None)
        else:
            c["rounds"][a+1][j] = None
        c.get("notified", {}).pop(token, None)


def champions(c):
    if c and c["phase"] == "done":
        return members(c, c["rounds"][-1][0])
    return []


def standings(s):
    board = {}
    for t in [*s.get("cups", []), s.get("cup")]:
        for uid in champions(t):
            row = board.setdefault(uid, dict(wins=0, managedWins=0, name=""))
            row["name"] = t["players"][uid]
            row["wins"] += 1
            if t.get("managed"):
                row["managedWins"] += 1
    return board


def grant(db, c):
    """Prizes, pending Discord awards and final result share the same store save."""
    s = db.s
    for uid in champions(c):
        s.setdefault("cup_awards", {})[uid] = c["id"]
        rewards = c.get("rewards", {})
        if any(rewards.values()) and uid not in c.get("paid", {}):
            db.pay(uid, "Победа в турнире №" + c["id"], **rewards)
            c.setdefault("paid", {})[uid] = dict(rewards)
    s.pop("cup_award_retry", None)
