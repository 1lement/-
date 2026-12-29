import time, asyncio, logging
from ..core.journal import stamp
from ..core.layout import channel
from ..cogs import guests as guests


def now():
    return int(time.time())


def dirty(z, line):
    z["dirty"] = now()
    z["history"] = (z.get("history", []) + [stamp(now())[12:20] + " " + line])[-100:]


def room(b, c, action, actor=""):
    s = b.s
    cid = str(c.id)
    r = s["rooms"].get(cid)
    if not r:
        return
    z = s.setdefault("live74", {}).setdefault(
        "r" + cid, dict(start=now(), cat="rooms", visitors=[], peak=0)
    )
    z.update(
        owner=r["owner"],
        name=getattr(c, "name", "Приват"),
        closed=action == "Закрыта",
        hidden=r.get("hidden"),
        locked=r.get("locked"),
        limit=getattr(c, "user_limit", 0),
    )
    for m in getattr(c, "members", []):
        if not m.bot and m.id not in z["visitors"]:
            z["visitors"].append(m.id)
    z["peak"] = max(z["peak"], len(getattr(c, "members", [])))
    dirty(z, action + " " + actor)


def voice(b, m, old, new):
    s = b.s
    u = str(m.id)
    g = m.guild
    if m.bot or g.id != s["guild"] or not s.get("ready"):
        return
    a = old.channel
    c = new.channel
    if not hasattr(c or a, "id") or s.get("logmode") == "debug":
        return b.journal.voice(m, old, new)
    hubs = {s["channels"].get(k) for k in ("Создать", guests.VOICE)}
    private = lambda ch: ch and (ch.id in hubs or str(ch.id) in s["rooms"])
    if a != c:
        if private(a):
            room(b, a, "Вышел", m.display_name)
        if private(c):
            room(b, c, "Вошёл", m.display_name)
    live = s.setdefault("live74", {})
    key = "v" + u
    z = live.get(key)
    if private(c) or not c:
        if z and not z.get("end"):
            z["end"] = now()
            dirty(z, "Отключение")
        return
    if z and z.get("end") and now() - z["end"] > 60:
        live[key + "-" + str(z["start"])] = live.pop(key)
        z = None
    if not z:
        p = b.db.user(u)
        z = live[key] = dict(
            owner=u, cat="voice", start=now(), sec=p["sec"], bp=p["bp"], route=[]
        )
    z.pop("end", None)
    if a != c:
        z["route"] = (z["route"] + [c.name])[-15:]
    z["name"] = c.name
    dirty(z, c.name + " • " + ("Мут" if new.self_mute or new.mute else "На связи"))


async def flush(b, g):
    s = b.s
    live = s.setdefault("live74", {})
    for key, z in list(live.items()):
        if z["cat"] == "rooms" and key[1:] not in s["rooms"] and not z.get("closed"):
            z["closed"] = True
            dirty(z, "Удалена")
        if z["cat"] == "voice" and not z.get("end"):
            m = g.get_member(int(z["owner"]))
            if not m or not m.voice or not m.voice.channel:
                z["end"] = now()
                dirty(z, "Нет в голосовом канале")
        closed = z.get("closed") or z.get("end")
        if z.get("end") and now() - z["end"] < 60:
            continue
        if (
            z.get("dirty")
            and now() - z["dirty"] < 2
            and now() - z.get("posted", 0) < 30
        ):
            continue
        if not z.get("dirty") and now() - z.get("posted", 0) < 300:
            continue
        cat = z["cat"]
        u = z["owner"]
        if not b.journal.enabled(cat) or s.get("logmode") == "minimal":
            if closed:
                live.pop(key, None)
            continue
        duration = b.clock(
            (z.get("end") or (z.get("dirty") if closed else now())) - z["start"]
        )
        rows = [
            "Участник  " + b.nick(g, u) + " · " + u,
            "Начало  " + stamp(z["start"]),
            "Длительность  " + duration,
        ]
        if cat == "rooms":
            title = "Приват закрыт" if closed else "Приватная комната"
            rows[0] = rows[0].replace("Участник", "Владелец", 1)
            rows += [
                "Канал  " + z["name"] + " · " + key[1:],
                "Доступ  "
                + ("Скрыт" if z["hidden"] else "Закрыт" if z["locked"] else "Открыт")
                + " • лимит "
                + str(z["limit"] or "∞"),
                f"Посетителей  {len(z['visitors'])} • пик {z['peak']}",
            ]
            extra = [b.nick(g, str(v)) + " · " + str(v) for v in z["visitors"]]
        else:
            title = "Сессия завершена" if closed else "Голосовая сессия"
            p = b.db.user(u)
            rows += [
                "Маршрут  " + " → ".join(z["route"][-4:]),
                "Активность  " + b.clock(max(0, p["sec"] - z["sec"])),
                f"Баланс BP  {p['bp'] - z['bp']:+} за сессию",
            ]
            extra = []
        rev = z["dirty"]
        try:
            msg = await b.journal.post(
                g,
                now(),
                cat,
                title,
                rows,
                previous=z.get("mid"),
                extra=extra + z["history"],
            )
            z.update(mid=msg.id, posted=now())
            if z["dirty"] == rev:
                z["dirty"] = 0
                if closed:
                    live.pop(key, None)
            b.db.save()
        except Exception:
            logging.exception("Карточка сессии")


async def operations(b, g):
    s = b.s
    if s.get("logmode") in ("minimal", "debug"):
        return
    items = []
    for key, z in list(s["cases"].items()):
        if z.get("signal"):
            kind = {
                "apply": "Заявка",
                "anon": "Анонимная жалоба",
                "report": "Жалоба",
                "idea": "Предложение",
                "leave": "Отпуск",
            }.get(z["type"], "Тикет")
            rows = ["Канал  <#" + str(z["c"]) + ">", "Статус  " + z["signal"]]
            if z["type"] != "anon":
                rows.insert(0, "Заявитель  " + b.nick(g, z["u"]) + " · " + z["u"])
            if z.get("operator"):
                rows.append("Штаб  " + z["operator"])
            items.append((z, "actions", kind + " №" + key, rows))
    cup = s.get("cup")
    if cup:
        items.append(
            (
                cup,
                "cup",
                "Турнир • " + cup["name"],
                [
                    "Этап  "
                    + {
                        "open": "Регистрация",
                        "live": "Матчи",
                        "done": "Завершён",
                        "cancelled": "Отменён",
                        "short": "Не хватает игроков",
                        "preparing": "Подготовка комнат",
                    }.get(cup["phase"], "Закрыт"),
                    "Игроков  " + str(len(cup["players"])),
                    "Раундов  " + str(len(cup["rounds"])),
                    "Канал  <#" + str(s["channels"].get("турниры")) + ">",
                ],
            )
        )
    for z, cat, title, rows in items:
        sig = str(rows)
        if z.get("logsig") == sig or not b.journal.enabled(cat):
            continue
        msg = await b.journal.post(g, now(), cat, title, rows, previous=z.get("logmid"))
        z.update(logmid=msg.id, logsig=sig)
        b.db.save()
