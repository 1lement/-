import sqlite3, json, time, random, copy
from datetime import datetime, timezone, timedelta
from pathlib import Path

MSK = timezone(timedelta(hours=3))


def day(t):
    return str(datetime.fromtimestamp(t, MSK).date())


def season(t):
    d = datetime.fromtimestamp(t, timezone.utc).replace(
        day=1, hour=19, minute=0, second=0, microsecond=0
    )

    def first(d):
        return d + timedelta(days=(3 - d.weekday()) % 7)

    if first(d).timestamp() > t:
        d = (d - timedelta(days=1)).replace(day=1)
    return str(first(d).date())


def lvl(x):
    return 1 + int(((1 + x / 125) ** 0.5 - 1))


def title(n):
    return next(
        v
        for k, v in [
            (200, "Абсолют"),
            (150, "Призрак бункера"),
            (100, "Хозяин пустоши"),
            (75, "Легенда острова"),
            (50, "Элита"),
            (35, "Специалист"),
            (25, "Ветеран"),
            (15, "Рейдер"),
            (10, "Боец"),
            (5, "Новобранец"),
            (1, "Выживший"),
        ]
        if n >= k
    )


rates = {
    "Старт вайпа": [15, 5, 20, 100, 25, 40, 250],
    "Антирейд": [10, 5, 15, 80, 20, 30, 150],
    "Рейд": [10, 5, 10, 50, 15, 25, 150],
    "Сбор": [5, 3, 5, 30, 10, 15, 75],
    "Тренировка": [5, 2, 0, 25, 0, 0, 75],
    "Собрание": [5, 3, 5, 20, 10, 15, 75],
    "Дополнительно": [3, 1, 0, 15, 0, 0, 75],
}


def fresh():
    return dict(bp=0, sec=0, events=0, raids=0, miss=0, contracts=0, stamp=0)


def player():
    return dict(**fresh(), xp=0, scrap=0, rep=0, leave=0, log=[], days={}, last=0)


def daily(p, t):
    days = p["days"]
    key = day(t)
    if key not in days:
        days[key] = dict(voice=0, group=0, msg=0, event=0, raid=0, done=[])
    return days[key]


class Store:
    def __init__(self, path):
        # A guild can be touched by the gateway loop and the web process at
        # the same time.  SQLite should wait briefly for the writer instead
        # of turning a transient lock into a lost installation checkpoint.
        self.db = sqlite3.connect(path, timeout=5.0)
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute(
            "create table if not exists bunker7(id integer primary key, value text)"
        )
        row = self.db.execute("select value from bunker7 where id=1").fetchone()
        self.s = (
            json.loads(row[0])
            if row
            else dict(
                guild=0,
                roles={},
                channels={},
                cats={},
                panels={},
                users={},
                events={},
                rooms={},
                cases={},
                queue=[],
                season=season(time.time()),
                archive={},
                jobs={},
                rate=copy.deepcopy(rates),
                voice=[3, 8, 2],
                serial=0,
            )
        )
        self.online = set()

        self._saved = row[0] if row else None

    def save(self):
        payload = json.dumps(self.s, ensure_ascii=False, separators=(",", ":"))
        if payload == self._saved:
            return
        for attempt in range(4):
            try:
                with self.db:
                    self.db.execute("replace into bunker7 values(1,?)", (payload,))
                self._saved = payload
                return
            except sqlite3.OperationalError as exc:
                message = str(exc).lower()
                if "locked" not in message and "busy" not in message:
                    raise
                if attempt == 3:
                    raise
                time.sleep(0.05 * (2**attempt))

    def backup(self, path):
        db = sqlite3.connect(path)
        try:
            self.db.backup(db)
        finally:
            db.close()

    def uid(self):
        self.s["serial"] += 1
        return str(self.s["serial"])

    def user(self, u):
        return self.s["users"].setdefault(str(u), player())

    def top(self, key="bp"):
        return sorted(
            self.online,
            key=lambda u: (
                -self.user(u)[key],
                -self.user(u)["events"],
                self.user(u)["miss"],
                -self.user(u)["sec"],
                self.user(u)["stamp"],
                u,
            ),
        )

    def rank(self, u, key="bp"):
        a = self.top(key)
        return a.index(u) + 1 if u in a else "—"

    def pay(self, u, why, bp=0, xp=0, scrap=0, *, journal=True):
        from .progress import remember
        p = self.user(u)
        remember(p)
        previous_scrap = p["scrap"]
        old = lvl(p["xp"])
        p["bp"] += bp
        p["xp"] += xp
        p["scrap"] += scrap
        if bp:
            p["stamp"] = time.time()
        for n in range(old + 1, lvl(p["xp"]) + 1):
            rewards=self.s.get("web_xp",{})
            prize = rewards.get("five",100) if n==5 else rewards.get("fifteen",300) if n==15 else rewards.get("level",25)*n
            p["scrap"] += prize
            self.s["queue"].append(
                dict(
                    id=self.uid(),
                    u=u,
                    n=n,
                    prize=prize,
                    rank=self.rank(u),
                    xp=self.rank(u, "xp"),
                )
            )
            why += f" · ур. {n} +{prize} скрапа"
        remember(p)
        delta = p["scrap"] - previous_scrap
        if journal and hasattr(self, "journal"):
            self.journal.money(u, why, bp, xp, delta)
        row = dict(at=int(time.time()), reason=why, bp=bp, xp=xp, scrap=delta, balance=p["scrap"])
        p["wallet12"] = [row, *p.get("wallet12", ())][:300]
        p["log"] = (
            [
                f"{datetime.now(MSK):%d.%m %H:%M} {why} {bp:+} BP {xp:+} XP {delta:+} скр."
            ]
            + p["log"]
        )[:300]

    def jobs(self, t):
        key = day(t)
        pool = [
            ["voice", 1800, "30 минут в голосе", 5, 15],
            ["voice", 3600, "1 час в голосе", 10, 25],
            ["msg", 10, "10 сообщений", 5, 15],
            ["group", 1800, "30 мин втроём", 10, 25],
            ["voice", 10800, "3 часа в голосе", 20, 50],
            ["group", 7200, "2 часа втроём", 20, 45],
            ["voice", 9000, "150 минут в голосе", 20, 45],
            ["voice", 18000, "5 часов в голосе", 35, 100],
            ["group", 14400, "4 часа втроём", 35, 100],
            ["voice", 16200, "270 минут в голосе", 35, 100],
        ]
        if key not in self.s["jobs"]:
            prev = self.s["jobs"].get(day(t - 86400), [None] * 3)
            rng = random.Random(key)
            j = [
                rng.choice([x for x in group if x != prev[i]])
                for i, group in enumerate([pool[:4], pool[4:7], pool[7:]])
            ]
            self.s["jobs"][key] = j
        return self.s["jobs"][key]

    def plan(self, e):
        j = self.jobs(e["end"])
        if day(e["end"]) > day(time.time()) and not e["cancel"]:
            j[1] = [
                "raid" if e["type"] == "Рейд" else "event",
                1,
                "Посетить рейд" if e["type"] == "Рейд" else "Посетить сбор",
                20,
                50,
            ]

    def award(self, u, t):
        p = self.user(u)
        d = daily(p, t)
        for i, (k, target, name, b, s) in enumerate(self.jobs(t)):
            if i not in d["done"] and d[k] >= target:
                d["done"].append(i)
                p["contracts"] += 1
                if len(d["done"]) >= 3:
                    p["triple12"] = 1
                self.pay(
                    u, name, b, [25, 75, 150][i], s + (50 if len(d["done"]) == 3 else 0)
                )

    def voice(self, ids, dt, t):
        rate, cap, minimum = self.s["voice"]
        ids = {u for u in ids if self.user(u)["leave"] <= t}
        if len(ids) < minimum:
            return
        for u in ids:
            p = self.user(u)
            d = daily(p, t)
            v = d["voice"]
            inc = max(0, min(dt, cap * 3600 - v))
            d["voice"] += inc
            p["sec"] += inc
            if len(ids) >= 3:
                d["group"] += inc
            n = d["voice"] // 600 - v // 600
            if n:
                self.pay(u, "Голос", rate * n, self.s.get("web_xp",{}).get("voice",20) * n)
            self.award(u, t)

    def create(self, kind, start, minutes, size, must, now):
        key = self.uid()
        r = self.s["rate"][kind][:]
        r[3]=r[3]*self.s.get("plus",{}).get("bonus",100)//100
        e = dict(
            type=kind,
            start=start,
            end=start + minutes * 60,
            size=size,
            must=must and start - now >= 7200 and r[2] > 0,
            rate=r,
            limits=[self.s.get("web_squad",{}).get(k,n) for k,n in zip(("rocket","cover","build","loot"),(2,5,2,2))],
            invited=list(self.online),
            votes={},
            seconds={},
            free=[u for u in self.online if self.user(u)["leave"] > start],
            closed=False,
            cancel=False,
            gap=False,
            mid=0,
        )
        self.s["events"][key] = e
        return key

    def vote(self, key, u, v, t):
        e = self.s["events"].get(key)
        if not e:
            raise ValueError("Этот сбор не найден. Откройте свежую карточку в «сборы».")
        if e["closed"] or t >= e["end"]:
            raise ValueError(
                "Сбор отменён. Баланс не изменён."
                if e["cancel"]
                else "Сбор завершён. Посмотрите результат в «рейтинг» → «Моя явка»."
            )
        if t >= e["start"] and e["type"] != "Антирейд":
            raise ValueError(
                "Сбор уже начался. Запись закрыта. Если вы на месте, попросите штаб подтвердить явку."
            )
        if u not in self.online:
            raise ValueError(
                "Для записи нужна роль состава. Если вас уже приняли, попросите штаб проверить роль."
            )
        if v not in (0, 1, 2):
            raise ValueError("Откройте актуальную карточку сбора.")
        a = e["votes"]
        if u not in e["invited"]:
            e["invited"].append(u)
            e["free"].append(u)
        old = a.get(u)
        wanted = e.setdefault("wanted", {})
        queue = e.setdefault("waiting", [p for p, answer in a.items() if answer == 3])
        if old == v or (old == 3 and wanted.get(u) == v):
            return False
        wanted[u] = v
        if e["type"] != "Антирейд" and v != 2 and sum(x < 2 for p, x in a.items() if p != u) >= e["size"]:
            v = 3
            if u not in queue:
                queue.append(u)
        elif u in queue:
            queue.remove(u)
        a[u] = v
        trail = e.setdefault("history", [])
        trail.append(dict(at=t, user=u, previous=old, answer=v, requested=wanted[u]))
        if v == 2 and old in (0, 1):
            for candidate in list(queue):
                if candidate not in self.online or a.get(candidate) != 3:
                    continue
                queue.remove(candidate)
                a[candidate] = wanted.get(candidate, 0)
                if candidate not in e["free"]:
                    e["free"].append(candidate)
                trail.append(
                    dict(
                        at=t,
                        user=candidate,
                        previous=3,
                        answer=a[candidate],
                        reserve=True,
                    )
                )
                e.setdefault("notify", []).append(candidate)
                break
        return True

    def finish(self, key, t, cancel=False):
        e = self.s["events"][key]
        if e["closed"]:
            return
        e["closed"] = True
        e["cancel"] = cancel
        e["result"] = {}
        e["finished"] = t
        e["published"] = True
        e["purge"] = bool(e.get("mid"))
        e["notify"] = []
        if not e.get("posted") or e["start"] - e["posted"] < 7200:
            e["must"] = False
        if cancel or e["type"] == "Антирейд":
            return
        r = e["rate"]
        need = min(1800, max(1, (min(e["end"], t) - e["start"]) // 2))
        for u in e["invited"]:
            v = e["votes"].get(u, 4)
            p = self.user(u)
            if v == 3:
                continue
            if (e["seconds"].get(u, 0) >= need or u in e.get("manual", {})) and v < 2:
                bp = r[3] + r[v]
                p["events"] += 1
                d = daily(p, t)
                d["event"] += 1
                if e["type"] == "Рейд":
                    p["raids"] += 1
                    d["raid"] += 1
                self.pay(u, e["type"] + " #" + key, bp, r[6], 30)
                self.award(u, t)
            elif (
                e["must"]
                and u not in e["free"]
                and u in self.online
                and not e["gap"]
                and p["leave"] <= t
                and t >= e["end"]
                and e["mid"]
            ):
                bp = -r[2 if v == 2 else 4 if v == 4 else 5]
                if v < 2:
                    p["miss"] += 1
                self.pay(u, "Штраф #" + key, bp)
            else:
                continue
            e["result"][u] = bp

    def rollover(self, t):
        if season(t) == self.s["season"]:
            return
        from .progress import capture_wipe
        boundary = int(datetime.fromisoformat(season(t)).replace(hour=22, tzinfo=MSK).timestamp())
        for p in self.s["users"].values():
            capture_wipe(p, boundary)
        top = self.top()
        self.s["archive"][self.s["season"]] = [[u, self.user(u)["bp"]] for u in top]
        for i, u in enumerate(top):
            if self.user(u)["bp"] > 0:
                sc, xp = (
                    [
                        (3000, 2000),
                        (2000, 1500),
                        (1500, 1000),
                        (1000, 750),
                        (1000, 750),
                    ][i]
                    if i < 5
                    else (500, 500)
                    if i < 10
                    else (150, 150)
                )
                self.pay(u, "Вайп #" + str(i + 1), 0, xp, sc)
        if self.s.get("plus",{}).get("reset",True):
            for p in self.s["users"].values():
                p.update(fresh())
        self.s["season"] = season(t)
