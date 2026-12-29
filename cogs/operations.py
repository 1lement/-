from ..core import window as private_window
"""Operations for one Discord guild. Route components through bot.handle."""

import asyncio, logging, time, os, re, datetime as dt
from pathlib import Path
import discord as d
import aiohttp
import portal
from ..core import access as ac
from ..core import health as h
from ..core import layout as l

keys = set(
    "undo9 steam9 full_setup maintenance activity inactive9 comms_lock squad position9 ready9 limits9 black9 unblack9 season9 vault9 stats9 restore9".split()
)
roles = ["Ракетчик", "Прикрытие", "Строитель", "Лутер"]
radio_lock = asyncio.Lock()
setup_lock = asyncio.Lock()
job = None


def maintenance(s):
    return s.get("maintenance9", 0) > time.time()


def guard(b, i, k):
    if k in ("full_setup", "wipe", "wipeconfirm") and (
        not i.guild or (i.user.id != i.guild.owner_id and not ac.technician(b.s,i.user))
    ):
        raise ValueError("Только владелец сервера или тех. администратор.")
    if (
        i.guild
        and str(i.user.id) in b.s.get("quarantine", {})
        and (i.user.id != i.guild.owner_id and not ac.technician(b.s,i.user))
        and not ac.privileged(b.s,i.user)
    ):
        raise ValueError(
            "Доступ приостановлен. Обратитесь к владельцу для проверки инцидента."
        )
    if maintenance(b.s) and ac.level(b.s,i.user)<3:
        raise ValueError(
            f"Технические работы до <t:{b.s['maintenance9']}:t>. Повторите после завершения."
        )


def audit(b, i, k, args, result):
    names = dict(
        undo9="Откат тарифа",
        wipe="План переустановки",
        wipeconfirm="Полный сброс",
        diag="Диагностика",
        diagnostic="Диагностика",
        bind8="Восстановление привязок",
        repair="Проверка структуры",
        upgrade="Обновление структуры",
        save8="Изменение привязки",
        toggle8="Переключение модуля",
        settings="Настройки",
        alarm="Антирейд дома",
        stop="Завершение сбора",
        cancel="Отмена сбора",
        comms_lock="Радиодисциплина",
        maintenance="Технические работы",
        limits9="Лимиты отряда",
        full_setup="Развёртывание сервера",
        black9="Чёрный список",
        season9="Новый сезон",
        mdconfirm="Решение модератора",
        job="Приём в клан",
        adjust="Изменение баланса",
        rates="Тарифы",
        newcup="Турнир",
        create="Сбор",
        refresh="Обновление панелей",
        exempt="Освобождение",
        mark="Явка",
        backup="Резервная копия",
        activity="Аналитика",
        restore9="Снятие ограничений",
    )
    if k not in names and k not in ac.STAFF | ac.LEAD:
        return
    if result in ("форма открыта", "ожидается подтверждение", "отменено"):
        return
    extra = getattr(i, "extras", {})
    if extra.get("pending"):
        return
    text = extra.get("delta") or (
        result
        if result.startswith("отказ")
        else extra.get(
            "outcome",
            "Панель открыта"
            if result in ("обработано", "запрос обработан")
            else result,
        )
    )
    channel = getattr(getattr(i, "channel", None), "name", "сервер")
    obj = (
        " · №" + args[0]
        if args and k in ("job", "stop", "cancel", "limits9", "mark")
        else ""
    )
    h.log(
        b,
        i.guild,
        i.user.id,
        names.get(k, "Управление · /" + k),
        f"Канал  #{channel}{obj}\nРезультат  {text[:270]}",
    )


def islink(v):
    return bool(
        re.fullmatch(
            r"(?:https?://)?(?:www\.)?steamcommunity\.com/(?:profiles|id)/[\w-]+/?|7656\d{13}",
            v.strip(),
            re.I,
        )
    )


def checklist(s, u, sid=None):
    if (
        str(u) in s.get("black", {})
        or s.get("verified9", {}).get(str(u)) in s.get("black", {})
        or sid
        and str(sid) in s.get("black", {})
    ):
        raise ValueError(
            "Ограничение на вступление. Обратитесь в поддержку для рассмотрения."
        )


async def steam(v, gid):
    key = portal.read(gid)
    if not key:
        raise ValueError(
            "Проверка Steam не настроена. Сообщите Лидеру или укажите число часов для ручной проверки."
        )
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=7)) as client:

        async def api(method, **params):
            async with client.get(
                "https://api.steampowered.com/" + method + "/",
                params=dict(key=key, **params),
                allow_redirects=False,
            ) as r:
                if r.status != 200:
                    raise ValueError(
                        "Steam недоступен. Повторите позднее или укажите часы вручную."
                    )
                return await r.json()

        v = v.strip().rstrip("/")
        sid = v.split("/")[-1]
        if "/id/" in v.lower():
            sid = (await api("ISteamUser/ResolveVanityURL/v1", vanityurl=sid))[
                "response"
            ].get("steamid", "")
        if not re.fullmatch("7656[0-9]{13}", sid):
            raise ValueError("Не найден SteamID64. Скопируйте ссылку профиля Steam.")
        games, bans, summary = await asyncio.gather(
            api("IPlayerService/GetOwnedGames/v1", steamid=sid),
            api("ISteamUser/GetPlayerBans/v1", steamids=sid),
            api("ISteamUser/GetPlayerSummaries/v2", steamids=sid),
        )
        if not summary["response"]["players"]:
            raise ValueError("Профиль Steam не найден. Проверьте ссылку.")
        game = next(
            (x for x in games["response"].get("games", []) if x["appid"] == 252490),
            None,
        )
        if not game or "playtime_forever" not in game:
            raise ValueError(
                "Нет открытых часов RUST. Steam → Изменить профиль → Приватность → откройте профиль, игровую информацию и время в играх. Либо укажите часы вручную."
            )
        ban = bans["players"][0]
        return dict(
            id=sid,
            hours=game["playtime_forever"] // 60,
            vac=ban["NumberOfVACBans"],
            game=ban["NumberOfGameBans"],
        )


async def application(b, i, x):
    u = str(i.user.id)
    checklist(b.s, u)
    confirmed = b.s.get("verified9", {}).get(u)
    if not islink(x[1]):
        if confirmed:
            x[-1] = f"Steam {confirmed} подтверждён. Часы указаны вручную.\n" + x[-1]
            return {"id": confirmed}
        return {}
    try:
        p = await steam(x[1], i.guild.id)
    except (aiohttp.ClientError, TimeoutError, KeyError, IndexError, TypeError):
        raise ValueError(
            "Steam не отвечает. Повторите позже или укажите часы вручную."
        ) from None
    checklist(b.s, u, p["id"])
    b.check(
        not confirmed or confirmed == p["id"],
        "Укажите свой подтверждённый профиль Steam.",
    )
    b.check(
        not any(
            other != u and otherid == p["id"]
            for other, otherid in b.s.get("verified9", {}).items()
        ),
        "Профиль уже привязан. Обратитесь в поддержку.",
    )
    state = "подтверждено" if confirmed else "не подтверждено"
    x[1] = str(p["hours"])
    x[-1] = (
        f"Steam {p['id']} · {p['hours']} ч RUST · VAC {p['vac']} · игровых банов {p['game']} · владение {state}\n"
        + x[-1]
    )
    b.db.user(u)["steam9"] = p
    return p


def positions(e):
    return "  ".join(
        f"{r[:3]} {list(e.get('squad', {}).values()).count(j)}/{n}"
        for j, (r, n) in enumerate(zip(roles, e.get("limits", [2, 5, 2, 2])))
    )


def select(e, u, n):
    if (
        e["closed"]
        or time.time() >= e["end"]
        or (e["type"] != "Антирейд" and time.time() >= e["start"])
    ):
        raise ValueError("Регистрация завершена. Обратитесь к командиру.")
    if e["votes"].get(u, 4) >= 2:
        raise ValueError("Сначала примите сбор или дождитесь места в основном составе.")
    roster = e.setdefault("squad", {})
    if n not in range(4):
        raise ValueError("Выберите роль из списка.")
    if (
        roster.get(u) != n
        and list(roster.values()).count(n) >= e.get("limits", [2, 5, 2, 2])[n]
    ):
        raise ValueError("Места закончились. Выберите другую роль.")
    roster[u] = n


def seen(b, c, t, seconds):
    for m in c.members:
        u = str(m.id)
        if u in b.db.online:
            p = b.db.user(u)
            p["seen9"] = t
            p["voice9"] = p.get("voice9", 0) + seconds


def inactive(b, u):
    t = time.time()
    p = b.db.user(u)
    return (
        u in b.db.online
        and p.get("leave", 0) < t
        and t - max(p.get("seen9", 0), p.setdefault("since9", t)) >= 604800
    )


def report(b, g):
    users = [
        u
        for u in sorted(b.db.online)
        if inactive(b, u) and (m := g.get_member(int(u))) and ac.level(b.s, m) == 1
    ]
    return (
        f"Состав · {len(b.db.online)}\nБез голоса и отметок 7 дней · {len(users)}\n"
        + "\n".join(f"<@{u}>" for u in users[:25]),
        [f"inactive9.{u}|{b.nick(g, u)[:55]}" for u in users[:25]],
    )


def panels(b, g):
    yield (
        "сейф-кодов",
        (
            4,
            "СЕЙФ КОДОВ",
            [
                "Доступ по ролям клана",
                "Коды видны только вам",
            ],
        ),
        ["vault9|Получить коды", "vault9.menu|Управление кодами"],
    )


def stats_panel(b):
    return (
        (1, "СТАТИСТИКА СБОРОВ", stats(b, 7)),
        ["stats9.7|7 дней", "stats9.30|30 дней", "stats9.0|Сезон"],
    )


def stats(b, days):
    since = time.time() - 86400 * days if days else b.s.get("season9", 0)
    events = [
        e
        for e in b.s["events"].values()
        if e["closed"] and not e["cancel"] and e["start"] >= since
    ]
    return [
        "За " + (str(days) + " дн." if days else "сезон"),
        f"Завершено сборов  {len(events)}",
        f"Подтверждено участий  {sum(len(b.events76.credited(e)) for e in events)}",
    ]


async def arrange(b, g):
    if not isinstance(g, d.Guild):
        return
    order = ["Лидер", ac.TECH, "Офицер", "Рейд-лидер", "Основа", "Рекрут", "Гость"]
    items = [g.get_role(b.s["roles"][name]) for name in order]
    if not all(r and r.is_assignable() for r in items):
        raise ValueError("Поднимите роль бота над ролями клана и повторите установку.")
    await g.edit_role_positions(
        positions={r: g.me.top_role.position - j - 1 for j, r in enumerate(items)},
        reason="БУНКЕР • иерархия",
    )
    if items[-1].id not in b.s.get("preserved", []):
        await items[-1].edit(colour=d.Colour(0x8996A9))


async def route(b, i, k, args, x, confirmed):
    g = i.guild
    s = b.s
    u = str(i.user.id)
    now = int(time.time())

    async def say(t, btn=None):
        return await b.reply(i, t, btn)

    async def ask(t):
        return await b.console8.ask(b, i, ".".join([k, *args]), x, t)

    if k == "full_setup":
        from . import settings
        return await settings.route(b, i, 'setup', ['full'], x, confirmed)
    if k == "legacy_full_setup":
        b.check(
            g.me.guild_permissions.administrator and "COMMUNITY" in g.features,
            "Включите Сообщество и выдайте боту Администратор. Поднимите роль бота над ролями клана.",
        )
        b.check(not s.get("rebuild"), "Завершите /factory_reset.")
        if not s["guild"] and h.candidates(g, s)[0]:
            raise ValueError(
                "Найдены прежние объекты. Сначала выполните /repair и проверьте ID."
            )
        if not confirmed:
            return await ask(
                f"Новой роли Лидер выдаётся Администратор. Уже есть каналов и категорий — {len(g.channels)}. Создать недостающие без удаления? Сохранятся существующие разрешения. Иерархия привязанных ролей будет настроена."
            )
        async with setup_lock:
            b.check(
                not b.busy and not s.get("radio"),
                "Завершите обслуживание и радиодисциплину.",
            )
            b.busy = True
            try:
                b.install74.backup(b, g)
                await b.setup(g, b.db)
                await arrange(b, g)
                s["ready"] = True
                s["heal9"] = True
                b.roster(g)
                b.db.save()
                b._scanned.clear()
                for name, card, buttons in b.panels(g):
                    await b.publish(b.chan(g, name), name, card, buttons)
                await b.events76.report(b, g)
            finally:
                b.busy = False
        return await say(
            "Сервер развёрнут. Проверьте /diag и права доступа в /settings."
        )
    if k == "maintenance":
        if not args:
            return await say(
                "Техработы активны" if maintenance(s) else "Выберите срок обслуживания",
                [f"maintenance.{n}|{n} мин" for n in (5, 15, 30, 60)]
                + ["maintenance.0|Завершить"],
            )
        duration = int(args[0])
        b.check(duration in (0, 5, 15, 30, 60))
        s["maintenance9"] = now + duration * 60
        return await say(
            f"Обслуживание до <t:{s['maintenance9']}:t>."
            if duration
            else "Работа возобновлена."
        )
    if k == "undo9":
        pair = s.get("beforeRate9")
        b.check(pair and pair[1] == s["voice"], "Нет доступного отката тарифа.")
        if not confirmed:
            return await b.console8.ask(
                b, i, k, pair, f"Вернуть тариф {pair[1]} → {pair[0]}?"
            )
        b.check(pair == x, "Тариф изменился. Откройте панель заново.")
        s["voice"] = s.pop("beforeRate9")[0]
        return await say("Тариф восстановлен · " + str(s["voice"]))
    if k == "steam9":
        b.check(islink(x[0]), "Скопируйте полную ссылку профиля Steam.")
        p = await application(b, i, ["", x[0], "", ""])
        return await say(
            f"Steam {p['id']} · RUST {p['hours']} ч · VAC {p['vac']} · игровых блокировок {p['game']}. Подтверждение через /steam."
        )
    if k == "stats9":
        return await say("\n".join(stats(b, int(args[0]))))
    if k == "activity":
        return await say(*report(b, g))
    if k == "inactive9":
        uid = args[0]
        m = g.get_member(int(uid))
        b.check(
            m and ac.level(s, m) == 1 and inactive(b, uid),
            "Участник вернулся, изменил роль или покинул сервер. Обновите отчёт.",
        )
        if len(args) == 1:
            return await say(
                m.mention,
                [
                    f"inactive9.{uid}.{op}|{label}"
                    for op, label in [
                        ("dm", "Напомнить"),
                        ("warn", "Выговор"),
                        ("kick", "Исключить"),
                    ]
                ],
            )
        if args[1] == "dm":
            await m.send(
                "БУНКЕР • Вас не было в голосе и на сборах неделю. Свяжитесь со штабом или оформите отпуск."
            )
            return await say("Напоминание отправлено.")
        return await b.mod74.prompt(b, i, int(uid), args[1], "Неактивность за 7 дней")
    if k == "black9":
        uid, why = x
        b.check(
            re.fullmatch(r"\d{15,20}", uid) and why.strip(),
            "Укажите числовой ID и причину.",
        )
        if not confirmed:
            return await ask(f"Ограничить вступление для {uid}? {why}")
        s.setdefault("black", {})[uid] = [why, u, now]
        return await say(
            "Добавлено ограничение для " + uid, ["unblack9." + uid + "|Снять"]
        )
    if k == "unblack9":
        if not confirmed:
            return await ask("Снять блокировку " + args[0] + "?")
        s.setdefault("black", {}).pop(args[0], None)
        return await say("Ограничение снято.")
    if k == "restore9":
        if not confirmed:
            return await ask("Завершить карантин? Роли потребуется вернуть вручную.")
        s.setdefault("quarantine", {}).pop(args[0], None)
        return await say("Карантин завершён.")
    if k == "season9":
        if not args:
            return await say(
                "Новый вайп. Выберите судьбу очков. Скрап, XP и история сохраняются.",
                ["season9.keep|Сохранить BP", "season9.reset|Обнулить BP"],
            )
        reset = args[0] == "reset"
        if not confirmed:
            return await ask(
                "Создать копию и открыть сезон? "
                + ("Все BP обнулятся." if reset else "BP сохранятся.")
            )
        b.check(
            not any(not z["closed"] for z in s["events"].values()),
            "Завершите открытые сборы.",
        )
        status = await h.backup(b, g, i.user)
        s["archive"]["Вайп " + str(now)] = [
            [uid, p["bp"]] for uid, p in s["users"].items()
        ]
        from ..core.progress import capture_wipe
        now = int(time.time())
        for p in s["users"].values():
            capture_wipe(p, now)
            if reset:
                p["bp"] = 0
        s["season9"] = now
        b.db.save()
        return await say(
            "Новый период. " + ("BP обнулены. " if reset else "BP сохранены. ") + status
        )
    if k == "comms_lock":
        return await comms(b, i, args[0] if args else "toggle")
    e = s["events"].get(args[0])
    b.check(e and not e["closed"] and e["end"] > now, "Сбор закрыт. Откройте архив.")
    if k == "squad":
        view = d.ui.View(timeout=None)
        view.add_item(
            b.console8.menu(
                "position9." + args[0],
                [(str(j), r) for j, r in enumerate(roles)],
                "Выберите специализацию",
            )
        )
        return await private_window.follow(i,
            positions(e)
            + "\n"
            + "\n".join(
                f"<@{uid}> · {roles[n]}"
                for uid, n in list(e.get("squad", {}).items())[:35]
            ),
            ephemeral=True,
            view=view,
        )
    if k == "limits9":
        limits = [int(v) for v in re.split(r"[/ ,]+", x[0].strip())]
        b.check(
            len(limits) == 4
            and all(
                list(e.get("squad", {}).values()).count(j) <= n <= 100
                for j, n in enumerate(limits)
            ),
            "Введите четыре лимита через пробел. Учитывайте занятые места.",
        )
        e["limits"] = limits
    elif k == "position9":
        select(e, u, int(i.data["values"][0]))
    elif k == "ready9":
        b.check(e["votes"].get(u, 4) < 2, "Сначала примите сбор.")
        e.setdefault("ready9", {})[u] = now
    b.db.save()
    return await say("Сохранено. " + positions(e))


async def radio_off(b, g):
    session = b.s.get("radio")
    if not session:
        return
    if session.get("mode") == "member":
        release = b.s.setdefault("radio_release", {})
        release.update({uid: True for uid in session["muted"]})
        b.s.pop("radio", None)
        b.db.save()
        await radio_restore(b, g)
        b.journal.emit("actions", "Связь восстановлена", f"Канал  <#{session['cid']}>")
        return
    c = g.get_channel(session["cid"])
    if c:
        fresh = await g.fetch_channel(c.id)
        ow = fresh.overwrites
        for target in list(ow):
            saved = session["old"].get(str(target.id))
            if saved and ow[target].speak == saved[1]:
                ow[target].speak = saved[0]
                if ow[target].is_empty():
                    del ow[target]
        await c.edit(overwrites=ow, reason="БУНКЕР • восстановление связи")
    b.s.pop("radio", None)
    b.db.save()
    b.journal.emit("actions", "Связь восстановлена", f"Канал  <#{session['cid']}>")


async def radio_restore(b, g, only=None):
    release = b.s.get("radio_release", {})
    for uid in list(release):
        if only is not None and str(only) != uid:
            continue
        m = g.get_member(int(uid))
        if not m:
            release.pop(uid, None)
        elif not getattr(m, "voice", None) or not m.voice.channel:
            continue
        else:
            # A separate disciplinary mute must never be cleared here.
            sanctioned = any(str(z.get("uid")) == uid and z.get("kind") == "voicemute"
                             and z.get("active") for z in b.s.get("discipline", {}).values())
            try:
                if m.voice.mute and not sanctioned:
                    await m.edit(mute=False, reason="БУНКЕР • завершение радиодисциплины")
            except d.HTTPException:
                continue
            release.pop(uid, None)
        b.db.save()


async def radio_mute_member(b, c, session, m):
    if (str(m.id) in session["muted"] or m.id == session["actor"]
            or ac.radio_protected(b.s, m) or not m.voice
            or m.voice.channel != c or m.voice.mute
            or str(m.id) in b.s.get("radio_release", {})):
        return "skip"
    if m.top_role >= c.guild.me.top_role:
        return "failed"
    uid = str(m.id)
    session["muted"].append(uid)
    b.db.save()
    try:
        await m.edit(mute=True, reason="БУНКЕР • радиодисциплина")
    except d.HTTPException:
        session["muted"].remove(uid)
        b.db.save()
        return "failed"
    return "muted"


def radio_minutes(s):
    return max(1, min(30, int(s.get("radio_settings", {}).get("minutes", 5))))


async def comms(b, i, action="toggle"):
    g = i.guild
    c = getattr(getattr(i.user, "voice", None), "channel", None)
    b.check(ac.radio_operator(b.s, i.user), "Нет разрешения на радиодисциплину.")
    b.check(action in ("toggle", "mute", "unmute"), "Неизвестное действие.")
    await private_window.defer(i, ephemeral=True, thinking=True)
    async with radio_lock:
        session = b.s.get("radio")
        if session:
            b.check(
                action != "mute", "Радиодисциплина уже активна. Сначала снимите мут."
            )
            b.check(ac.privileged(b.s, i.user) or session["actor"] == i.user.id
                    or (c and c.id == session["cid"])
                    or getattr(getattr(i.user, "guild_permissions", None), "administrator", False),
                    "Снять мут может командир, Лидер или разрешённый сотрудник в этом войсе.")
            await radio_off(b, g)
            wait = len(b.s.get("radio_release", {}))
            return await b.reply(i, "Связь восстановлена." + (f" Ожидают восстановления: {wait}." if wait else ""))
        if action == "unmute":
            await radio_restore(b, g)
            return await b.reply(i, "Активного массового мута нет.")
        b.check(
            isinstance(c, d.VoiceChannel) and c != g.afk_channel,
            "Войдите в обычный голосовой канал сервера (не АФК).",
        )
        b.check(
            c.permissions_for(g.me).mute_members,
            "Выдайте боту право «Отключать микрофон участникам» в этом голосовом канале.",
        )
        minutes = radio_minutes(b.s)
        session = dict(mode="member", cid=c.id, muted=[], actor=i.user.id, end=int(time.time())+minutes*60)
        b.s["radio"] = session
        b.db.save()
        counts = {"muted":0, "skip":0, "failed":0}
        for m in list(c.members):
            counts[await radio_mute_member(b,c,session,m)] += 1
        b.journal.emit("actions", "Радиодисциплина", f"Канал <#{c.id}> • мут {counts['muted']} • ошибок {counts['failed']}")
        return await b.reply(
            i, f"Радиодисциплина в #{c.name} на {minutes} мин. Замучено: {counts['muted']}; пропущено: {counts['skip']}; ошибок: {counts['failed']}."
            + (" Проверьте права и высоту роли бота." if counts["failed"] else ""),
            ["comms_lock.unmute|Снять мут"]
        )


async def voice(b, m, before, after):
    session = b.s.get("radio")
    if m.guild.id != b.s.get("guild") or before.channel == after.channel:
        return
    if session and session.get("mode") == "member":
        async with radio_lock:
            if b.s.get("radio") is not session:
                await radio_restore(b, m.guild, m.id)
                return
            if getattr(before.channel, "id", None) == session["cid"]:
                if m.id == session["actor"]:
                    await radio_off(b, m.guild)
                    return
                uid = str(m.id)
                if uid in session["muted"]:
                    session["muted"].remove(uid)
                    b.s.setdefault("radio_release", {})[uid] = True
                    b.db.save()
            await radio_restore(b, m.guild, m.id)
            if (getattr(after.channel, "id", None) == session["cid"]
                    and session["end"] > time.time()):
                await radio_mute_member(b, after.channel, session, m)
        return
    if str(m.id) in b.s.get("radio_release", {}):
        async with radio_lock:
            await radio_restore(b, m.guild, m.id)
    if (
        session
        and m.guild.id == b.s["guild"]
        and getattr(before.channel, "id", 0) == session["cid"]
        and before.channel != after.channel
        and (session["actor"] == m.id or ac.privileged(b.s,m))
    ):
        async with radio_lock:
            if b.s.get("radio") is session:
                await radio_off(b, m.guild)


async def strip(b, g, m, z):
    if not m or ac.level(b.s, m) >= 2:
        return
    remove = [
        r
        for r in m.roles
        if r.id in [b.s["roles"].get(k) for k in l.jobs + ["Рекрут", "Основа"]]
    ]
    if remove:
        await m.remove_roles(*remove, reason="БУНКЕР • 3 активных выговора")
    z["strip9"] = False
    b.db.save()


async def security(b, entry):
    if b.s.get('safe_install'):
        return  # Do not automatically revoke pre-existing staff roles.
    if getattr(entry, "action", None) not in (
        d.AuditLogAction.channel_delete,
        d.AuditLogAction.kick,
    ):
        return
    g = entry.guild
    actor = g.get_member(entry.user_id) if getattr(entry, "user_id", None) else None
    if not actor or actor.bot or actor.id == g.owner_id:
        return
    t = entry.created_at.timestamp()
    key = f"{actor.id}.{entry.action.value}"
    bucket = b.s.setdefault("audit9", {})
    for name, events in list(bucket.items()):
        if max(events.values(), default=0) < time.time() - 60:
            bucket.pop(name)
    recent = bucket.setdefault(key, {})
    if str(entry.id) in recent:
        return
    recent[str(entry.id)] = t
    if sum(abs(t - x) <= 10 for x in recent.values()) < 3:
        return
    uid = str(actor.id)
    if uid in b.s.setdefault("quarantine", {}):
        return
    b.s["quarantine"][uid] = int(time.time())
    b.db.save()
    removed = []
    try:
        if ac.level(b.s, actor) == 2:
            for r in actor.roles:
                if (
                    r.id
                    in ac.all_ids(b.s,l.staff)
                    | ac.external_ids(b.s)
                    and r.is_assignable()
                ):
                    await actor.remove_roles(
                        r, reason="БУНКЕР • аварийная приостановка полномочий"
                    )
                    removed.append(r.name)
    finally:
        text = f"{actor} ({uid}) · серия действий за 10 секунд. Снятые роли — {', '.join(removed) or 'нет'}. Проверьте права вручную."
        await h.alert(
            b, g, "Экстренное уведомление", text, "Сверьте журнал аудита Discord."
        )
        for m in {g.owner} - {None}:
            try:
                await m.send(text)
            except d.HTTPException:
                logging.warning("Не доставлено владельцу")
        c = b.chan(g, "безопасность")
        if b.journal.private(c):
            await c.send(
                "Проверка полномочий " + uid,
                view=b.buttons("restore9." + uid + "|Снять карантин"),
            )


async def watch(b, g):
    s = b.s
    now = int(time.time())
    if not s.get("ready") or s.get("rebuild") or maintenance(s):
        return
    if (
        not s.get('safe_install')
        and not s.get("quarantine")
        and not s.get("radio")
        and ac.enabled(s, "heal9")
        and getattr(b, "config", {})
        .get("modules", {})
        .get("heal9", {})
        .get("enabled", True)
    ):
        lost = [
            n
            for group, items in h.index().items()
            for n in items
            if n not in ("мейн","обновления") and s[group].get(n) and not h.get(g, group, s[group][n])
        ]
        if lost and not setup_lock.locked():
            async with setup_lock:
                if b.busy:
                    return
                b.busy = True
                try:
                    await b.setup(g, b.db)
                    await b.install74.reconcile(b, g)
                    for n in lost:
                        s["panels"].pop(n, None)
                    await h.alert(
                        b,
                        g,
                        "Восстановление структуры",
                        ", ".join(lost),
                        "Проверьте /diag и назначения ролей. Прежняя переписка не возвращается.",
                    )
                finally:
                    b.busy = False
    from bunker_installation import active
    for z in b.mod74.cases(s).values() if active(s,"moderation") else ():
        if z.get("strip9") and z["active"] and z["end"] > now:
            m = g.get_member(int(z["uid"]))
            if (
                m
                and sum(
                    v["active"] and v["kind"] == "warn" and v["end"] > now
                    for _, v in b.mod74.history(s, m.id)
                )
                >= 3
            ):
                await strip(b, g, m, z)
    b.roster(g)
    for u in b.db.online:
        b.db.user(u).setdefault("since9", now)
    current = dt.datetime.now(b.MSK)
    week = current.strftime("%G-%V")
    c = b.chan(g,"аналитика") if active(s,"progress") else None
    if (
        current.weekday() == 0
        and current.hour >= 12
        and s.get("report9") != week
        and b.journal.private(c)
    ):
        text, btn = report(b, g)
        await c.send(
            embed=h.embed("Активность за неделю", text + "\n" + "\n".join(stats(b, 7))),
            view=b.buttons(*btn) if btn else None,
        )
        s["report9"] = week
    for key, e in s["events"].items() if active(s,"events") and ac.enabled(s,"events") else ():
        if (
            not e["closed"]
            and e.get("mid")
            and not e.get("rollcall")
            and 0 < e["start"] - now <= 600
            and e["type"] in ("Рейд", "Старт вайпа")
        ):
            c = b.chan(g, "сборы")
            if c:
                await c.send(
                    "Проверка готовности • " + e["type"],
                    view=b.buttons(f"ready9.{key}|Я готов", f"squad.{key}|Роли"),
                )
                e["rollcall"] = True
    b.db.save()


async def pulse(b):
    while not b.bot.is_closed():
        try:
            g = b.bot.get_guild(b.s["guild"])
            if g and b.bot.is_ready() and not g.unavailable:
                r = b.s.get("radio")
                if r and r["end"] <= time.time():
                    async with radio_lock:
                        await radio_off(b, g)
                if b.s.get("radio_release"):
                    async with radio_lock:
                        await radio_restore(b, g)
                if Path("data/restarted").exists() and g.owner:
                    await g.owner.send(
                        "БУНКЕР перезапущен. "
                        + Path("data/restarted").read_text(encoding="utf8")
                    )
                    Path("data/restarted").unlink()
        except Exception:
            logging.exception("Контроль связи")
            if b.s.get("radio"):
                await h.alert(
                    b,
                    b.bot.get_guild(b.s["guild"]),
                    "Радиодисциплина",
                    "Не удалось вернуть связь.",
                    "Проверьте право «Говорить» и управление разрешениями.",
                )
        await asyncio.sleep(4)


def start(b):
    global job
    if job is None or job.done():
        if b.s.get("radio"):
            b.s["radio"]["end"] = 0
        job = asyncio.create_task(pulse(b))


def register(b):
    async def check(i):
        try:
            name = i.data.get("name", "")
            guard(b, i, name)
            b.community.guard(b, i, name)
            rule = getattr(b, "config", {}).get("commands", {}).get(name, {})
            required = rule.get("access", "GUEST")
            action = {"raid-alert":"alarm","factory_reset":"wipe","staff_roles":"extroles",
                      "unblacklist":"unblack9","Открыть досье":"Открыть_досье"}.get(name,name)
            override = ac.decision(b.s,i.user,action)
            if override is False and not (name == "comms_lock" and ac.radio_operator(b.s,i.user)):
                raise ValueError("Это действие закрыто матрицей полномочий.")
            if required == "OWNER" and (i.user.id != i.guild.owner_id and not ac.technician(b.s,i.user)):
                raise ValueError(
                    "Команда доступна владельцу сервера или тех. администратору."
                )
            if (
                ac.level(b.s, i.user)
                < ["GUEST", "MEMBER", "OFFICER", "LEADER", "OWNER"].index(required)
                and not (override and required in ("MEMBER","OFFICER"))
                and (i.user.id != i.guild.owner_id and not ac.technician(b.s,i.user))
                and not (
                    ac.raid_lead(b.s, i.user) and name in ("raid-alert", "comms_lock")
                )
                and not (name == "comms_lock" and ac.radio_operator(b.s, i.user))
            ):
                raise ValueError(
                    "Недостаточно прав. Откройте /guide и уточните должность у Лидера."
                )
        except ValueError as exc:
            await private_window.respond(i, str(exc), ephemeral=True)
            return False
        return True

    b.tree.interaction_check = check

    @b.tree.command(
        name="unblacklist", description="Снять ограничение по Discord ID или SteamID64"
    )
    async def remove(i: d.Interaction, identifier: str):
        if not identifier.isdecimal():
            return await private_window.respond(i, "Введите цифровой ID.", ephemeral=True)
        await b.handle(i, "unblack9." + identifier)
