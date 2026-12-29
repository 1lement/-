"""Personal progress for one guild. Views never create players or distribute rewards."""
import logging
from datetime import datetime, timedelta

from cogs import cup_rules as cups
from . import themes
from .engine import MSK, day, lvl, title

MISSIONS = {
    "voice": ("20 минут в зачётном голосе", 1200, "мин"),
    "msg": ("5 зачтённых сообщений", 5, "сообщ."),
    "event": ("Участие в сборе", 1, "сбор"),
    "done": ("Закрыть контракт", 1, "контракт"),
}
PRIZE = 20
BADGES = {
    "radio": ("На связи", "Час в голосе", "sec", 3600),
    "deal": ("Контрактник", "Закрыть контракт", "contracts", 1),
    "veteran": ("Ветеран", "10 сборов", "events", 10),
    "assault": ("Штурмовик", "5 рейдов", "raids", 5),
    "triple": ("Без остатка", "3 контракта за день", "triple12", 1),
    "scout": ("Разведчик", "Достичь 5 уровня", "level", 5),
    "path": ("Свой путь", "Забрать личную награду", "missions12", 1),
    "ally": ("Надёжное плечо", "3 очка репутации", "rep", 3),
    "podium": ("Призёр", "Взять бронзу в турнире", "bronze", 1),
    "champ": ("Чемпион арены", "Победить в турнире", "wins", 1),
    "pass": ("Финишная прямая", "Достичь 10-й ступени пропуска", "tier", 10),
}
FRAMES = {
    "base": ("Сталь", 0), "signal": ("Сигнал", 1),
    "polar": ("Полярная", 4), "gold": ("Золото", 8),
}


def threshold(e):
    return min(1800, max(1, (min(e["end"], e.get("finished", e["end"])) - e["start"]) // 2))


def credited(e):
    if e.get("cancel") or not e.get("closed"):
        return set()
    return {u for u in e.get("result", {}) if e.get("votes", {}).get(u, 4) < 2 and
            (u in e.get("manual", {}) or e.get("seconds", {}).get(u, 0) >= threshold(e))}


def tier(p):
    return max(0, min(10, p.get("bp", 0) // 100))


def unlocked(p, **extra):
    metrics = dict(p, level=lvl(max(0, p.get("xp", 0))),
                   tier=max(tier(p), p.get("paid_tier", 0)), **extra)
    return {key for key, (_, _, k, goal) in BADGES.items()
            if metrics.get(k, 0) >= goal or key in p.get("badges12", ())}


def remember(p, earned=None):
    earned = unlocked(p) if earned is None else earned
    if earned and earned != set(p.get("badges12", ())):
        p["badges12"] = sorted(earned)


def weekly(p, now):
    today = datetime.fromtimestamp(now, MSK).date()
    monday = today - timedelta(days=today.weekday())
    seconds = sum(r.get("voice", 0) for k, r in p.get("days", {}).items()
                  if str(monday) <= k <= str(today))
    badges = unlocked(p)
    return dict(week=str(monday), minutes=int(seconds // 60), tier=tier(p),
                badges=[v[0] for k, v in BADGES.items() if k in badges])


def rewards(db, now):
    """Existing automatic payments. The read and manual claim paths never call this."""
    for uid in list(db.online):
        p = db.user(uid)
        score = weekly(p, now)
        remember(p)
        if score["minutes"] >= 180 and p.get("paid_week") != score["week"]:
            p["paid_week"] = score["week"]
            db.pay(uid, "Еженедельная награда · 3 ч", 0, 50, 50)
        key = db.s["season"]
        if p.get("paid_season") != key:
            p.update(paid_season=key, paid_tier=0)
        if score["tier"] > p.get("paid_tier", 0):
            count = score["tier"] - p.get("paid_tier", 0)
            p["paid_tier"] = score["tier"]
            db.pay(uid, "Сезонный пропуск", 0, 0, count * 25)


def counter(row, key):
    return len(row.get("done", ())) if key == "done" else int(row.get(key, 0))


COUNTERS = ("voice", "msg", "event", "raid", "done")


def capture_wipe(p, when):
    remember(p)
    row = p.get("days", {}).get(day(when), {})
    p["wipe12"] = dict(start=when, values={k: counter(row, k) for k in COUNTERS})


def periods(s, p, now):
    today = datetime.fromtimestamp(now, MSK).date()
    auto = datetime.fromisoformat(s["season"]).replace(hour=22, tzinfo=MSK)
    start = max(int(auto.timestamp()), int(s.get("season9") or 0))
    mark = p.get("wipe12", {})
    days = p.get("days", {})

    def totals(first, wipe=False):
        rows = [r for k, r in days.items() if first <= k <= str(today)]
        baseline = mark.get("values", {}) if wipe and mark.get("start") == start else {}
        return dict(first=first, approximate=bool(wipe and not baseline and days.get(first)),
                    **{k: max(0, sum(counter(r, k) for r in rows) - baseline.get(k, 0))
                       for k in COUNTERS})

    return [totals(str(today - timedelta(days=n))) for n in (6, 29)] + [totals(day(start), True)]


def available(s, p, today, key):
    row = p.get("days", {}).get(today, {})
    limits = {"msg": s.get("web_xp", {}).get("daily", 50),
              "voice": s.get("voice", (3, 8, 2))[1] * 3600,
              "done": len(s.get("jobs", {}).get(today, (0, 1, 2)))}
    return key not in limits or counter(row, key) + MISSIONS[key][1] <= limits[key]


def mission(p, today):
    m = p.get("mission12", {})
    if m.get("day") != today or m.get("key") not in MISSIONS:
        return None
    key = m["key"]
    name, goal, unit = MISSIONS[key]
    count = max(0, counter(p.get("days", {}).get(today, {}), key) - m["base"])
    scale = 60 if key == "voice" else 1
    return dict(key=key, name=name, unit=unit, count=min(goal, count) // scale,
                goal=goal // scale, ready=count >= goal, paid=bool(m.get("paid")))


def history(s, u, now):
    raids, tournaments, peers = [], [], set()
    earliest = now - 30 * 86400
    for key, e in s.get("events", {}).items():
        if u not in e.get("result", {}):
            continue
        roster = credited(e)
        if u not in roster:
            continue
        end = e.get("finished") or e.get("end", 0)
        if e.get("type") == "Рейд":
            raids.append(dict(at=e.get("start") or end, name="Рейд №" + str(key),
                              bp=e["result"][u]))
        if earliest <= end <= now:
            peers.update(roster)
    for c in [*s.get("cups", ()), s.get("cup")]:
        if not c or c.get("phase") != "done" or not c.get("rounds"):
            continue
        key = cups.entrant(c, u)
        if not key or key not in c["rounds"][0]:
            continue
        end = c.get("finished") or c.get("start", 0)
        if earliest <= end <= now:
            peers.update(cups.members(c, key))
        result = ("Победа" if u in cups.champions(c) else
                  "Бронза" if key == c.get("bronzeWinner") else "Участие")
        tournaments.append(dict(at=c.get("start") or end, name=c.get("name", "Турнир"),
                                mode=cups.format_name(c), result=result))
    for rows in raids, tournaments:
        rows.sort(key=lambda r: r["at"], reverse=True)
    return raids, tournaments, peers - {u}


def joined(s, u, p):
    return max([p.get("joined12", 0)] + [z.get("finished") or 0
               for z in s.get("cases", {}).values() if str(z.get("u")) == u
               and z.get("type") == "apply" and z.get("closed")
               and z.get("signal") in ("Принят в клан", "Принят")])


def thanks(p, now, peers):
    recent = {k: t for k, t in p.get("thanks12", {}).items() if t > now - 604800}
    used = any(day(t) == day(now) for t in recent.values())
    return recent, used, set() if used else peers.difference(recent)


def cosmetics(s, p, u, tournaments, roles):
    wins = sum(r["result"] == "Победа" for r in tournaments)
    bronze = sum(r["result"] == "Бронза" for r in tournaments)
    triple = any(len(row.get("done", ())) >= 3 for row in p.get("days", {}).values())
    earned = unlocked(p, wins=wins or int(u in s.get("cup_honours", {})),
                      bronze=bronze, triple12=int(triple))
    level = lvl(max(0, p.get("xp", 0)))
    options = {"auto": title(level)}
    for k in BADGES:
        if k in earned:
            options[k] = BADGES[k][0]
    for key, _, name, _ in cups.tier_config(s):
        if str(s.get("cup_tier_ids", {}).get(str(key), "")) in roles:
            options[f"arena{key}"] = name
    pins = [k for k in p.get("pins12", ()) if k in earned][:3]
    frames = [dict(key=k, name=v, need=n, open=len(earned) >= n) for k, (v, n) in FRAMES.items()]
    frame = next((f["key"] for f in frames if f["open"] and f["key"] == p.get("frame12")), "base")
    selected = p.get("title12", "auto")
    return dict(level=level, nextXP=125 * ((level + 1)**2 - 1), floorXP=125 * (level**2 - 1),
                titles=options, title=selected if selected in options else "auto",
                pins=pins, frames=frames, frame=frame, wins=wins,
                badges=[dict(key=k, name=v[0], hint=v[1], open=k in earned)
                        for k, v in BADGES.items()])


def snapshot(s, u, now, roles=(), member_name=None):
    p = s.get("users", {}).get(u, {})
    today = day(now)
    raids, tournaments, peers = history(s, u, now)
    look = cosmetics(s, p, u, tournaments, roles)
    week = weekly(p, now)
    paid = p.get("paid_tier", 0) if p.get("paid_season") == s["season"] else 0
    _, used, eligible = thanks(p, now, peers)
    members = []
    if member_name:
        for uid in sorted(eligible):
            name = member_name(uid)
            if name:
                members.append(dict(id=uid, name=name))
    wallet = p.get("wallet12", [])
    owned = p.get("owned", [3])
    return dict(**look, today=today, rev=p.get("revision12", 0), joined=joined(s, u, p),
                periods=periods(s, p, now), rep=p.get("rep", 0), thanked=used, peers=members,
                raids=raids, cups=tournaments, mission=mission(p, today), reward=PRIZE,
                choices=[dict(key=k, name=v[0], available=available(s, p, today, k))
                         for k, v in MISSIONS.items()],
                season=s["season"], tier=week["tier"], paidTier=paid,
                week=week["week"], minutes=week["minutes"], weeklyPaid=p.get("paid_week") == week["week"],
                skin=p.get("skin", 3), themes=[dict(id=j, name=themes.names[j % 9],
                    palette=themes.palettes[j // 9][0], price=themes.price(j), owned=j in owned)
                    for j in range(36)], wallet=wallet, legacy=p.get("log", [])[len(wallet):])


def apply(db, u, op, choice, rev, today, now, roles=(), member_name=None):
    """Validate and commit once without yielding. Pay only server-side prices."""
    users = db.s["users"]
    p = users.get(u, {})
    if type(rev) is not int or rev != p.get("revision12", 0) or today != day(now):
        raise ValueError("Карточка устарела. Обновите профиль.")
    if not isinstance(choice, str) or not 1 <= len(choice) <= 24:
        raise ValueError("Проверьте выбранное действие.")
    changes, credit, recipient = {}, 0, None
    if op == "skin":
        if choice not in {str(j) for j in range(36)}:
            raise ValueError("Неизвестный стиль")
        j = int(choice)
        owned = p.get("owned", [3])
        if j not in owned:
            credit = -themes.price(j)
            if p.get("scrap", 0) + credit < 0:
                raise ValueError(f"Стиль стоит {-credit} скрапа. На балансе {p.get('scrap', 0)}.")
            reason = "Стиль " + themes.name(j)
            changes["owned"] = [*owned, j]
        changes["skin"] = j
    elif op == "start":
        if choice not in MISSIONS or mission(p, today):
            raise ValueError("Выбрать задание можно один раз в день.")
        if not available(db.s, p, today, choice):
            raise ValueError("Остатка дневного лимита недостаточно. Выберите другую цель.")
        row = p.get("days", {}).get(today, {})
        changes["mission12"] = dict(day=today, key=choice, base=counter(row, choice))
    elif op == "claim":
        current = mission(p, today)
        if not current or current["key"] != choice or current["paid"] or not current["ready"]:
            raise ValueError("Награда недоступна. Проверьте задание и дату.")
        changes.update(mission12={**p["mission12"], "paid": True}, missions12=p.get("missions12", 0) + 1)
        credit, reason = PRIZE, "Личное задание · " + current["name"]
    elif op == "thanks":
        _, _, peers = history(db.s, u, now)
        recent, used, eligible = thanks(p, now, peers)
        if used or choice not in eligible or not member_name or not member_name(choice):
            raise ValueError("Сейчас нельзя поблагодарить этого игрока.")
        changes["thanks12"] = {**recent, choice: now}
        recipient = choice
    elif op in ("title", "pin", "frame"):
        _, tournaments, _ = history(db.s, u, now)
        view = cosmetics(db.s, p, u, tournaments, roles)
        earned = [a["key"] for a in view["badges"] if a["open"]]
        changes["badges12"] = earned
        if op == "pin" and choice in earned:
            pins = view["pins"]
            if choice in pins:
                pins.remove(choice)
            elif len(pins) < 3:
                pins.append(choice)
            else:
                raise ValueError("В витрине три места. Сначала снимите один знак.")
            changes["pins12"] = pins
        elif op == "title" and choice in view["titles"]:
            changes["title12"] = choice
        elif op == "frame" and any(f["key"] == choice and f["open"] for f in view["frames"]):
            changes["frame12"] = choice
        else:
            raise ValueError("Оформление ещё не открыто.")
    else:
        raise ValueError("Неизвестное действие профиля.")
    # All modified containers are replaced, so copies preserve even the nested values.
    saved = {k: users[k].copy() if k in users else None for k in (u, recipient) if k}
    try:
        p = db.user(u)
        p.update(**changes, revision12=rev + 1)
        if recipient:
            target = db.user(recipient)
            target["rep"] = target.get("rep", 0) + 1
            remember(target)
        if credit:
            db.pay(u, reason, scrap=credit, journal=False)
        remember(p)
        db.save()
    except Exception:
        for k, old in saved.items():
            if old is None:
                users.pop(k, None)
            else:
                users[k].clear()
                users[k].update(old)
        raise
    if credit and hasattr(db, "journal"):
        try:
            db.journal.money(u, reason, 0, 0, credit)
        except Exception:
            logging.exception("Дополнительный журнал недоступен. Операция сохранена в профиле.")
