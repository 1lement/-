from ..core import window as private_window
import render_budget
from ..core import access as access8
import logging
import time, asyncio, secrets, logging, re, io, collections
from datetime import timedelta
import discord as d
from ..core.layout import *
from ..core.engine import lvl, day
from ..cogs import cards as cards73

forms = {
    "lookup": ["Discord ID участника"],
    "mdreason": ["Причина или текст заметки"],
    "mdtime": ["Срок в минутах", "Причина"],
    "mdappeal": ["Текст обжалования"],
    "mdsearch": ["ID пользователя или номер дела"],
    "mdwords": ["Через запятую, дефис для отключения"],
    "mdedit": ["Значение (роль, ник или изменение баланса)", "Причина"],
    "mdfind": ["Фрагмент текста из журнала"],
    "mdaccess": ["Действие (английский код)", "Минимальная должность 1–5"],
}
commands = set(forms) | set(
    "desk security mdaction mdfile mdhistory mdcase mdrevoke mdreject mdapprove mdconfirm mdnotes mdstats mdactive mdfilter mdguard mdlock clearok mdtype mdpolicy mdevidence mdtemplate".split()
)
labels = dict(
    warn="Предупреждение",
    mute="Мут",
    unmute="Снять мут",
    voicemute="Голосовой мут",
    voicefree="Снять войс-мут",
    deaf="Отключить звук",
    hear="Вернуть звук",
    kick="Кик",
    tempban="Временный бан",
    ban="Бан",
    unban="Разбан",
    note="Заметка штаба",
    trial="Испытательный срок",
    afk="Перенести в АФК",
    disconnect="Отключить",
    nickname="Никнейм",
    role="Выдать роль",
    remove="Снять роль",
    bp="BP",
    scrap="Скрап",
    xp="XP",
)
limits = {k: 1 for k in labels} | dict(
    clear=1, kick=2, tempban=3, ban=4, unban=4, role=4, remove=4, bp=3, scrap=3, xp=3
)
edits = {"role", "remove", "nickname", "bp", "scrap", "xp"}
timed = {"mute", "tempban", "voicemute", "trial"}
pending = {}
spams = {}
guard_hits = {}
recent = collections.defaultdict(list)
gate = asyncio.Lock()


def rank(s, m):
    if access8.leader(m, s):
        return 6
    if access8.external(s, m):
        return 5
    return max(
        [
            6 - n
            for n, k in enumerate(staff)
            if any(r.id == s["roles"].get(k) for r in m.roles)
        ]
        + [0]
    )


def allowed(s, m, k, target=None):
    g = m.guild
    if (
        m.bot
        or g.id != s["guild"]
        or rank(s, m) < s.get("modrights", {}).get(k, limits.get(k, 1))
    ):
        return False
    if k in ("xp", "scrap", "bp") and not access8.leader(m, s):
        return False
    if target and access8.level(s, target) >= 2 and not access8.leader(m, s):
        return False
    if target and k != "note":
        if (
            target.bot
            or target.id in (g.owner_id, m.id)
            or rank(s, target) >= rank(s, m)
        ):
            return False
        if target.top_role >= g.me.top_role or (
            not access8.leader(m, s) and m.top_role <= target.top_role
        ):
            return False
    return True


def cases(s):
    return s.setdefault("discipline", {})


def history(s, u):
    return [(key, z) for key, z in reversed(list(cases(s).items())) if z["uid"] == u]


def reputation(s, u):
    now = time.time()
    return max(
        0,
        100
        - sum(
            z.get("loss", 0)
            for key, z in history(s, u)
            if not z.get("revoked") and now - z["at"] < 2592000
        ),
    )


def queue(i, **data):
    token = secrets.token_hex(7)
    pending[token] = dict(by=i.user.id, gid=i.guild.id, exp=time.time() + 30, **data)
    return token


def take(i, token):
    p = pending.get(token)
    if (
        not p
        or p["by"] != i.user.id
        or p["gid"] != i.guild.id
        or p["exp"] < time.time()
    ):
        raise ValueError(
            "Подтверждение истекло или отменено. Откройте действие заново."
        )
    return pending.pop(token)


def report(b, title, actor, *rows, cat="discipline"):
    b.journal.emit(
        cat, title, "Исполнитель  " + str(actor) + " · " + str(actor.id), *rows
    )


async def notify(b, g, key, z, text, appeal=False):
    try:
        m = g.get_member(z["uid"]) or await b.bot.fetch_user(z["uid"])
        pic = await render_budget.render(
            cards73.log,
            2 if appeal else 1,
            "delete" if appeal else "voice",
            text,
            "ДЕЛО  /  " + key,
            [
                "Причина  " + z["reason"],
                "Срок  " + str(z.get("minutes", 0) or "—") + " мин",
            ],
        )
        await m.send(
            f"БУНКЕР • дело №{key} • " + text + "\n" + z["reason"][:700],
            file=d.File(io.BytesIO(pic), filename="case.gif"),
            view=b.buttons("mdappeal." + key + "|Обжаловать") if appeal else None,
        )
    except Exception:
        b.journal.emit("discipline", "ЛС не доставлено", "Дело №" + key)


async def apply(b, i, p):
    g = i.guild
    s = b.s
    u = p["uid"]
    m = g.get_member(u)
    k = p["kind"]
    duration = p["minutes"]
    why = p["reason"][:380]
    value = p.get("value", "")
    b.check(
        not b.busy
        and allowed(s, i.user, k, m)
        and (m or k == "unban")
        and u not in (g.owner_id, i.user.id),
        "Недостаточно прав или неверный ID.",
    )
    if why == "Неактивность за 7 дней":
        from ..cogs import operations as bunker

        b.check(bunker.inactive(b, str(u)), "Активность изменилась. Обновите отчёт.")
    if k in timed:
        b.check(
            1 <= duration <= (40320 if k == "mute" else 525600),
            "Проверьте срок. Мут до 28 дней.",
        )
    if k in timed | {"ban"}:
        b.check(
            not any(z["active"] and z["kind"] == k for _, z in history(s, u)),
            "Уже есть активное дело этого типа.",
        )
    key = b.db.uid()
    now = int(time.time())
    reason = f"Bunker74:case {key} / {i.user.id} / " + why
    expiry = now + duration * 60 if duration else 0
    z = dict(
        uid=u,
        actor=i.user.id,
        kind=k,
        reason=why,
        at=now,
        minutes=duration,
        end=expiry,
        active=k in timed | {"warn", "ban"},
        loss=5 if k == "warn" else 10 if k in ("mute", "voicemute", "kick") else 0,
    )
    if k == "warn":
        z["end"] = now + 2592000
        count = 1 + sum(
            v["active"] and v["kind"] == "warn" and v["end"] > now
            for _, v in history(s, u)
        )
        if count >= 3:
            from ..cogs import operations as bunker

            z["strip9"] = True
            cases(s)[key] = z
            b.db.save()
            await bunker.strip(b, g, m, z)
    elif k == "mute":
        b.check(not m.is_timed_out(), "Действует другой мут")
        await m.timeout(timedelta(minutes=duration), reason=reason)
    elif k == "unmute":
        await m.timeout(None, reason=reason)
    elif k in ("voicemute", "voicefree", "deaf", "hear", "afk", "disconnect"):
        b.check(m.voice and m.voice.channel, "Участник вне войса")
        if k in ("afk", "disconnect"):
            dest = b.chan(g, "АФК") if k == "afk" else None
            b.check(k != "afk" or dest)
            await m.move_to(dest, reason=reason)
        elif k in ("deaf", "hear"):
            await m.edit(deafen=k == "deaf", reason=reason)
        else:
            if k == "voicemute":
                b.check(not m.voice.mute, "Микрофон уже отключён.")
            await m.edit(mute=k == "voicemute", reason=reason)
    elif k == "kick":
        await m.kick(reason=reason)
    elif k in ("tempban", "ban"):
        await g.ban(m, reason=reason, delete_message_seconds=0)
    elif k == "unban":
        await g.unban(d.Object(id=u), reason=reason)
    elif k == "nickname":
        await m.edit(nick=value[:32], reason=reason)
    elif k in ("role", "remove"):
        b.check(
            value in jobs + ["Основа", "Рекрут"],
            "Допустимы специализации, Основа и Рекрут.",
        )
        r = g.get_role(s["roles"].get(value, 0))
        b.check(
            r
            and r.is_assignable()
            and not r.permissions.value
            and (admin(i.user) or r < i.user.top_role)
        )
        await (m.add_roles if k == "role" else m.remove_roles)(r, reason=reason)
        if k == "role" and value in base and b.guests.guest(s, m):
            await m.remove_roles(g.get_role(s["roles"]["Гость"]), reason=reason)
    elif k in ("bp", "xp", "scrap"):
        delta = int(value)
        b.check(
            str(u) in b.db.online
            and abs(delta) <= 100000
            and b.db.user(str(u))[k] + delta >= 0
        )
        b.db.pay(str(u), "Дело " + key, **{k: delta})
    if k in ("unmute", "voicefree", "unban"):
        for _, v in history(s, u):
            if (
                v["kind"]
                in {
                    "unmute": ["mute"],
                    "voicefree": ["voicemute"],
                    "unban": ["ban", "tempban"],
                }[k]
            ):
                v["active"] = False
    z["value"] = value
    z["evidence"] = p.get("evidence", "")
    cases(s)[key] = z
    b.db.save()
    report(
        b,
        labels[k] + " • №" + key,
        i.user,
        f"Участник  {m or u} · {u}",
        ("Служебная запись" if k == "note" else "Причина  " + why),
        value or (f"Срок  {duration} мин" if duration else ""),
        f"Автомут  {z['auto']} мин" if z.get("auto") else "",
    )
    if k in timed | {"warn", "kick", "ban"}:
        await notify(b, g, key, z, labels[k], True)
    await b.reply(i, "Готово • дело №" + key, ["mdcase." + key + "|Открыть дело"])


async def release(g, key, z):
    m = g.get_member(z["uid"])
    k = z["kind"]
    if k in ("tempban", "ban"):
        try:
            ban = await g.fetch_ban(d.Object(id=z["uid"]))
        except d.NotFound:
            logging.info(
                "Операция пропущена, используется резервный вариант", exc_info=True
            )
        else:
            if (ban.reason or "").startswith("Bunker74:case " + key + " /"):
                await g.unban(ban.user, reason="Bunker74:case " + key + " / снятие")
            else:
                raise ValueError("В Discord действует другой бан")
    elif k == "voicemute" and m:
        if not m.voice:
            raise ValueError("Ожидание входа в войс")
        if m.voice.mute:
            await m.edit(mute=False, reason="Bunker74:case " + key)
    elif (k == "mute" or z.get("auto")) and m and m.is_timed_out():
        if (
            abs(
                m.timed_out_until.timestamp()
                - (z["at"] + 60 * z.get("auto", z["minutes"]))
            )
            < 15
        ):
            await m.timeout(None, reason="Bunker74:case " + key)
    z["active"] = False


async def prompt(b, i, u, k, why, minutes=0, value="", evidence=""):
    m = i.guild.get_member(u)
    b.check(k in labels and allowed(b.s, i.user, k, m) and (m or k == "unban"))
    token = queue(
        i, uid=u, kind=k, reason=why, minutes=minutes, value=value, evidence=evidence
    )
    await b.reply(
        i,
        f"{labels[k]} • {m or u} ({u})\n{why}\n"
        + (f"{minutes} мин" if minutes else value),
        ["mdconfirm." + token + "|Да, подтвердить", "abort8." + token + "|Отмена"],
    )


async def run(b, i, k, a, x):
    g = i.guild
    s = b.s
    actor = i.user
    if k == "mdappeal":
        z = cases(s).get(a[0])
        b.check(z and actor.id == z["uid"] and not z.get("appeal"))
        z["appeal"] = x[0]
        report(b, "Обжалование №" + a[0], actor, x[0])
        return await b.reply(i, "Передано штабу.")
    b.check(g and allowed(s, actor, "desk"))
    if k == "desk":
        v = b.buttons(
            "lookup|Поиск по ID",
            "mdactive|Активные дела",
            "mdsearch|Найти дело",
            "mdstats|Аналитика",
            "mdfind|Поиск по логам",
            "security|Защита",
        )
        v.add_item(
            d.ui.UserSelect(placeholder="Выберите участника", custom_id="b7:mdfile")
        )
        return await private_window.follow(i,
            "Центр модерации • дел " + str(len(cases(s))), ephemeral=True, view=v
        )
    if k == "mdfind":
        data = b.journal.sql.execute(
            "select t,title,body from records where instr(body,?) or instr(title,?) order by id desc limit 10",
            (x[0], x[0]),
        ).fetchall()
        return await b.reply(
            i,
            "\n".join(f"<t:{t}:f> {title} • {body[:100]}" for t, title, body in data)
            or "Нет записей",
        )
    if k == "mdstats":
        rows = [z for z in cases(s).values() if time.time() - z["at"] < 2592000]
        return await b.reply(
            i,
            "За 30 дней • "
            + str(len(rows))
            + " дел\n"
            + "\n".join(
                f"<@{u}> • {n} решений"
                for u, n in collections.Counter(z["actor"] for z in rows).items()
            )
            + "\nОбжалований "
            + str(sum("appeal" in z for z in rows)),
        )
    if k in ("security", "mdguard", "mdwords", "mdaccess", "mdlock", "mdpolicy"):
        return await security(b, i, k, a, x)
    if k == "clearok":
        async with gate:
            return await purge(b, i, take(i, a[0]))
    if k == "mdconfirm":
        async with gate:
            return await apply(b, i, take(i, a[0]))
    if k in ("mdsearch", "mdcase", "mdapprove", "mdreject", "mdrevoke", "mdevidence"):
        key = x[0] if x else a[0]
        z = cases(s).get(key)
        if not z and k == "mdsearch":
            return await run(b, i, "mdhistory", [key], [])
        b.check(z, "Дело не найдено")
        if k in ("mdapprove", "mdreject", "mdrevoke"):
            original = g.get_member(z["actor"])
            b.check(
                admin(actor)
                or (
                    rank(s, actor) >= 4
                    and actor.id != z["uid"]
                    and (not original or rank(s, actor) > rank(s, original))
                    and allowed(s, actor, z["kind"], g.get_member(z["uid"]))
                )
            )
            async with gate:
                b.check(not z.get("revoked"))
                if k != "mdreject":
                    if z["active"]:
                        await release(g, key, z)
                    z["revoked"] = True
                z["decision"] = (
                    ("Отклонено" if k == "mdreject" else "Отменено")
                    + " • "
                    + actor.display_name
                )
                b.db.save()
                report(b, "Решение №" + key, actor, z["decision"])
                await notify(b, g, key, z, z["decision"])
        if k == "mdevidence":
            return await b.reply(
                i, z.get("evidence", "") or "Нет вложенных доказательств"
            )
        return await b.reply(
            i,
            f"Дело №{key} • {labels[z['kind']]} • <@{z['uid']}>\nИсполнитель <@{z['actor']}> • <t:{z['at']}:f>\n{z['reason']} {z.get('value', '')}\n"
            + ("Активно" if z["active"] else "Закрыто")
            + "\n"
            + z.get("appeal", "")
            + "\n"
            + z.get("decision", ""),
            [
                f"mdevidence.{key}|Доказательства",
                f"mdrevoke.{key}|Отменить дело",
                f"mdreject.{key}|Отклонить жалобу",
            ],
        )
    if k in ("mdactive", "mdhistory", "mdnotes"):
        rows = (
            [
                (key, z)
                for key, z in reversed(list(cases(s).items()))
                if (z["active"] or ("appeal" in z and "decision" not in z))
            ]
            if k == "mdactive"
            else [
                (key, z)
                for key, z in history(s, int(a[0]))
                if k != "mdnotes" or z["kind"] == "note"
            ]
        )
        page = (
            int(a[0 if k == "mdactive" else 1])
            if len(a) > (0 if k == "mdactive" else 1)
            else 0
        )
        start = page * 12
        opts = [
            f"mdcase.{key}|№{key} {labels[z['kind']]}"
            for key, z in rows[start : start + 12]
        ]
        if start + 12 < len(rows):
            opts.append(
                k
                + ("." + a[0] if k != "mdactive" else "")
                + "."
                + str(page + 1)
                + "|Далее"
            )
        return await b.reply(
            i,
            "\n".join(
                f"№{key} <@{z['uid']}> {labels[z['kind']]} "
                + (f"<t:{z['end']}:R>" if z["active"] and z["end"] else "")
                for key, z in rows[start : start + 12]
            )
            or "Пусто",
            opts + ["desk|Главная"],
        )
    u = int(x[0] if k == "lookup" else a[0])
    m = g.get_member(u)
    if k in ("lookup", "mdfile"):
        if not m:
            return await b.reply(
                i,
                "Участник вне сервера",
                [f"mdhistory.{u}|Дела", f"mdreason.{u}.unban|Разбан"],
            )
        q = b.db.user(str(u))
        return await b.reply(
            i,
            f"{m.mention} • {u}\n" + ", ".join(r.name for r in m.roles[1:]),
            [
                f"mdaction.{u}|Наказания",
                f"mdtype.{u}|Роли и экономика",
                f"mdhistory.{u}|История",
                f"mdreason.{u}.note|Заметка",
                f"mdnotes.{u}|Заметки",
                f"mdtemplate.{u}|Шаблоны",
                "desk|Главная",
            ],
            (
                3,
                m.display_name,
                [
                    f"Уровень {lvl(q['xp'])} • BP {q['bp']} • Скрап {q['scrap']}",
                    "Репутация " + str(reputation(s, u)) + "/100",
                    "В голосе " + b.clock(q["sec"]),
                    f"Сборы {q['events']} • рейды {q['raids']}",
                    f"Контракты {q['contracts']} • дел {len(history(s, u))}",
                ],
            ),
        )
    if k == "mdtemplate":
        templates = [
            ("Флуд", [0, 10, 60]),
            ("Оскорбление", [30, 180, 1440]),
            ("Провокация", [0, 60, 360]),
            ("Реклама", [60, 1440, 0]),
            ("Помехи в войсе", [15, 60, 720]),
        ]
        if len(a) == 1:
            return await b.reply(
                i,
                "Выберите нарушение",
                [f"mdtemplate.{u}.{j}|{v[0]}" for j, v in enumerate(templates)],
            )
        why, steps = templates[int(a[1])]
        n = sum(
            v["reason"] == why
            and time.time() - v["at"] < 2592000
            and not v.get("revoked")
            for _, v in history(s, u)
        )
        t = steps[min(2, n)]
        return await prompt(b, i, u, "mute" if t else "warn", why, t)
    if k in ("mdaction", "mdtype"):
        return await b.reply(
            i,
            "Участник " + str(u),
            [
                ("mdedit" if op in edits else "mdtime" if op in timed else "mdreason")
                + f".{u}.{op}|{name}"
                for op, name in labels.items()
                if (op in edits) == (k == "mdtype")
                and op != "unban"
                and allowed(s, actor, op, m)
            ]
            + ["desk|Назад"],
        )
    evidence = ""
    if len(a) > 2:
        msg = await i.channel.fetch_message(int(a[2]))
        b.check(msg.author.id == u)
        evidence = msg.jump_url + "\n" + msg.content[:1500]
    return await prompt(
        b,
        i,
        u,
        a[1],
        x[-1],
        int(x[0]) if k == "mdtime" else 0,
        x[0] if k == "mdedit" else "",
        evidence,
    )


def match(m, uid, kind, word):
    if (
        m.pinned
        or m.is_system()
        or m.author == m.guild.me
        or (uid and m.author.id != uid)
    ):
        return False
    if word and word.casefold() not in m.content.casefold():
        return False
    return {
        "все": True,
        "боты": m.author.bot,
        "медиа": bool(m.attachments),
        "ссылки": "http" in m.content,
        "упоминания": bool(m.mentions),
        "команды": m.content.startswith(("!", "/")),
    }.get(kind, False)


def clearance(b, i):
    return (
        i.guild
        and allowed(b.s, i.user, "clear")
        and isinstance(i.channel, d.TextChannel)
        and i.channel.permissions_for(i.user).manage_messages
        and i.channel.permissions_for(i.guild.me).manage_messages
        and i.channel_id
        not in [
            b.s["channels"].get(k)
            for k in ("логи", "модерация", "безопасность", "мейн", "вступить-в-клан")
        ]
        and i.channel_id not in [z["id"] for z in b.s.get("ai", {}).values()]
        and i.channel_id not in [z["c"] for z in b.s["cases"].values()]
        and not b.busy
    )


async def purge(b, i, p):
    b.check(clearance(b, i) and p["cid"] == i.channel_id)
    c = i.channel
    ids = set(p["ids"])
    reason = "Bunker74:clear " + str(i.user.id) + " " + p["reason"][:300]
    msgs = [
        m
        async for m in c.history(limit=5000, before=d.Object(id=max(ids) + 1))
        if m.id in ids
        and match(m, p["uid"], p["kind"], p["word"])
        and (admin(i.user) or access8.level(b.s, m.author) < 2)
    ]
    done = []
    old = []
    new = []
    for m in msgs:
        (
            old if (d.utils.utcnow() - m.created_at).total_seconds() > 1209400 else new
        ).append(m)
    for batch in [new[j : j + 100] for j in range(0, len(new), 100)] + [
        [m] for m in old
    ]:
        staffer = i.guild.get_member(i.user.id)
        if (
            b.busy
            or not staffer
            or not allowed(b.s, staffer, "clear")
            or not c.permissions_for(staffer).manage_messages
        ):
            break
        b.journal.clearing = getattr(b.journal, "clearing", {}) | {
            m.id: time.time() + 300 for m in batch
        }
        b.journal.clear_channels = getattr(b.journal, "clear_channels", {}) | {
            c.id: time.time() + 30
        }
        try:
            if len(batch) > 1:
                await c.delete_messages(batch, reason=reason)
            else:
                current = await c.fetch_message(batch[0].id)
                if not match(current, p["uid"], p["kind"], p["word"]):
                    continue
                await current.delete()
            done.extend(batch)
        except d.Forbidden:
            break
        except d.HTTPException:
            continue
    b.journal.sql.executemany(
        "delete from messages where id=?", [(m.id,) for m in done]
    )
    report(
        b,
        "Очистка чата",
        i.user,
        "Канал  " + c.mention,
        f"Удалено  {len(done)} из {len(ids)}",
        f"Авторов  {len(set(m.author.id for m in done))}",
        "Причина  " + p["reason"],
    )
    await b.reply(i, f"Удалено {len(done)} из {len(ids)}")


def register(b):
    @b.tree.command(
        name="clear", description="Удалить сообщения без закрепов и панелей Бункера"
    )
    @d.app_commands.choices(
        тип=[
            d.app_commands.Choice(name=k, value=k)
            for k in ("все", "боты", "медиа", "ссылки", "упоминания", "команды")
        ]
    )
    async def clear(
        i: d.Interaction,
        количество: d.app_commands.Range[int, 1, 1000],
        участник: d.Member = None,
        тип: str = "все",
        текст: str = "",
        причина: str = "Очистка",
    ):
        await private_window.defer(i, ephemeral=True, thinking=True)
        access8.authorize(b.s, i, "clear")
        if not clearance(b, i):
            return await b.reply(
                i, "Проверьте канал, должность и право «Управлять сообщениями»."
            )
        uid = участник.id if участник else None
        ids = []
        async for m in i.channel.history(limit=5000):
            if match(m, uid, тип, текст) and (
                admin(i.user) or access8.level(b.s, m.author) < 2
            ):
                ids.append(m.id)
            if len(ids) >= количество:
                break
        if not ids:
            return await b.reply(i, "Нет совпадений среди последних 5000 сообщений")
        p = dict(
            ids=ids,
            cid=i.channel_id,
            reason=причина[:300],
            uid=uid,
            kind=тип,
            word=текст,
        )
        if ids:
            token = queue(i, **p)
            return await b.reply(
                i,
                f"Будет удалено {len(ids)} сообщений из {i.channel.mention}. Это необратимо.",
                [f"clearok.{token}|Да, подтвердить", f"abort8.{token}|Отмена"],
            )

    @b.tree.context_menu(name="Открыть досье")
    async def dossier(i: d.Interaction, участник: d.Member):
        await b.handle(i, "mdfile." + str(участник.id))

    @b.tree.context_menu(name="Предупредить автора")
    async def evidence(i: d.Interaction, сообщение: d.Message):
        if (
            not i.guild
            or not allowed(b.s, i.user, "warn")
            or not b.journal.allowed_chat(i.guild.id, i.channel_id)
        ):
            return await private_window.respond(i,
                "Проверьте должность, канал и права на это действие.", ephemeral=True
            )
        await b.handle(i, f"mdreason.{сообщение.author.id}.warn.{сообщение.id}")

    @b.tree.command(name="moderation", description="Панель модератора")
    async def moderation(i: d.Interaction):
        await b.handle(i, "desk")

    @b.tree.command(name="history", description="Дела участника")
    async def hist(i: d.Interaction, участник: d.Member):
        await b.handle(i, "mdhistory." + str(участник.id))

    @b.tree.command(name="case", description="Номер дела")
    async def case(i: d.Interaction, номер: int):
        await b.handle(i, "mdcase." + str(номер))

    def register_one(op):
        async def callback(i: d.Interaction, участник: d.Member):
            await b.handle(
                i, ("mdtime" if op in timed else "mdreason") + f".{участник.id}.{op}"
            )

        b.tree.command(name=op, description=labels[op])(callback)

    for op in (
        "warn",
        "mute",
        "unmute",
        "voicemute",
        "voicefree",
        "kick",
        "ban",
        "tempban",
    ):
        register_one(op)

    @b.tree.command(name="slowmode", description="Задержка чата в секундах")
    async def slowmode(i: d.Interaction, секунды: d.app_commands.Range[int, 0, 21600]):
        access8.authorize(b.s, i, "slowmode")
        if (
            not i.guild
            or not allowed(b.s, i.user, "desk")
            or not i.channel.permissions_for(i.user).manage_channels
            or not b.journal.allowed_chat(i.guild.id, i.channel_id)
        ):
            return await private_window.respond(i,
                "Проверьте должность, канал и права на это действие.", ephemeral=True
            )
        await private_window.defer(i, ephemeral=True)
        await i.channel.edit(slowmode_delay=секунды, reason="Bunker74:slowmode")
        report(b, "Изменена задержка", i.user, i.channel.mention, str(секунды) + " сек")
        await b.reply(
            i,
            f"Интервал сообщений теперь {секунды} с."
            if секунды
            else "Медленный режим отключён.",
        )

    @b.tree.command(
        name="lock", description="Ограничение чатов • подтверждение владельца"
    )
    async def lock(i: d.Interaction):
        await b.handle(i, "mdlock")

    @b.tree.command(name="unlock", description="Снятие ограничений владельцем")
    async def unlock(i: d.Interaction):
        await b.handle(i, "mdlock.off")

    @b.tree.command(name="unban", description="Разбан по ID")
    async def unban(i: d.Interaction, идентификатор: str):
        await b.handle(i, "mdreason." + идентификатор + ".unban")


async def security(b, i, k, a, x):
    s = b.s
    g = i.guild
    b.check(admin(i.user))
    if k == "mdwords":
        s["blockedwords"] = (
            []
            if x[0] == "-"
            else [v.strip().lower() for v in x[0].split(",") if v.strip()]
        )
    if k == "mdguard":
        b.check(a[0] in ("filter", "ladder"))
        s[a[0]] = not s.get(a[0])
    if k == "mdaccess":
        b.check(x[0] in limits and limits[x[0]] <= int(x[1]) <= 5)
        s.setdefault("modrights", {})[x[0]] = int(x[1])
    if k == "mdlock":
        b.check(admin(i.user))
        if not a:
            return await b.reply(
                i,
                "Изменится право отправки сообщений для обычных ролей в общении, медиа и гостевом чате. Новые гостевые входы и комнаты приостановятся.",
                ["mdlock." + ("off" if s.get("lock74") else "on") + "|Подтверждаю"],
            )
        async with gate:
            if a[0] == "on":
                b.check(not s.get("lock74"))
                data = s["lock74"] = {}
                for name in ["общение", "медиа", "гостевое-общение"]:
                    c = b.chan(g, name)
                    if not c:
                        continue
                    for r in [g.default_role] + [
                        g.get_role(s["roles"].get(n, 0))
                        for n in ("Основа", "Рекрут", "Гость")
                    ]:
                        if not r:
                            continue
                        ow = c.overwrites_for(r)
                        if ow.send_messages == False:
                            continue
                        data[f"{c.id}.{r.id}"] = ow.send_messages
                        b.db.save()
                        ow.send_messages = False
                        await c.set_permissions(r, overwrite=ow, reason="Bunker74:lock")
            else:
                for key, v in list(s.get("lock74", {}).items()):
                    cid, rid = map(int, key.split("."))
                    c = g.get_channel(cid)
                    r = g.get_role(rid)
                    if c and r:
                        ow = c.overwrites_for(r)
                        if ow.send_messages == False:
                            ow.send_messages = v
                            await c.set_permissions(
                                r, overwrite=ow, reason="Bunker74:lock"
                            )
                    del s["lock74"][key]
                s.pop("lock74", None)
    if k != "security":
        report(b, "Настройки безопасности", i.user, k, " ".join(a), cat="security")
    await b.reply(
        i,
        "Безопасность • "
        + ("Ограничения включены" if s.get("lock74") else "Обычный режим")
        + "\nМинимальный ранг 1 — модератор, 5 — лидер. Разрешено только повышение порога.\n"
        + str(limits),
        [
            "mdguard.filter|Фильтр " + ("✓" if s.get("filter") else "выкл."),
            "mdguard.ladder|Автомут " + ("✓" if s.get("ladder") else "выкл."),
            "mdwords|Словарь",
            "mdaccess|Права",
            "mdlock|Снять ограничения" if s.get("lock74") else "mdlock|Ограничить чаты",
        ],
    )


async def filter_message(b, m):
    if (
        not b.s.get("filter")
        or not b.journal.allowed_chat(m.guild.id, m.channel.id)
        or has(b.s, m.author, staff)
    ):
        return False
    t = time.time()
    guard = b.s.get("web_guard", {})
    exceptions=b.s.get("web_exceptions",{})
    if str(m.channel.id) in exceptions.get("text",[]) or any(str(role.id) in exceptions.get("roles",[]) for role in m.author.roles):
        return False
    text = m.content.lower()
    arr = spams[m.author.id] = [
        (v, w) for v, w in spams.get(m.author.id, []) if t - v < guard.get("window",5)
    ][-100:] + [(t, text)]
    letters = [c for c in m.content if c.isalpha()]
    caps = guard.get("caps", 0)
    blocked=exceptions.get("domains",[])
    hosts=re.findall(r"(?<![\w.-])(?:[a-z0-9-]+\.)+[a-z]{2,63}\b",text) if blocked else []
    if (
        len(arr) >= guard.get("burst",6)
        or (text and sum(w == text for _, w in arr) >= guard.get("duplicates",3))
        or len(m.mentions) > guard.get("mentions",4)
        or (caps and len(letters)>=10 and sum(c.isupper() for c in letters)*100>=caps*len(letters))
        or (guard.get("invites",True) and ("discord.gg/" in text or "discord.com/invite/" in text))
        or any(host==domain or host.endswith("."+domain) for host in hosts for domain in blocked)
        or any(w in text for w in b.s.get("blockedwords", []))
    ):
        await m.delete()
        if guard and b.s.get("ladder") and not m.author.guild_permissions.administrator:
            hits = guard_hits[m.author.id] = [v for v in guard_hits.get(m.author.id,[]) if t-v<600]+[t]
            if len(hits)>=guard["strikes"] and not m.author.is_timed_out():
                guard_hits.pop(m.author.id,None)
                try:
                    await m.author.timeout(timedelta(minutes=guard["timeout"]),reason="BUNKER · фильтр чата")
                except d.HTTPException:
                    logging.warning("Не удалось применить автомут на сервере %s", m.guild.id)
        report(
            b,
            "Фильтр чата",
            m.guild.me,
            "Автор  " + m.author.display_name,
            "Канал  " + m.channel.mention,
        )
        return True
    return False


async def audit(b, e):
    kind = e.action.name
    if getattr(e, "user_id", 0) == e.guild.me.id:
        if b.s.get("logmode") != "debug" and kind == "member_move":
            moved = getattr(getattr(e.extra, "channel", None), "id", 0)
            if str(moved) in b.s["rooms"]:
                return True
        if b.s.get("logmode") != "debug" and (
            str(getattr(e, "reason", "")).startswith("Bunker74:")
            or (
                kind.startswith(("channel_", "overwrite_"))
                and str(getattr(e, "_target_id", None)) in b.s["rooms"]
            )
        ):
            return True
        if (
            kind in ("message_delete", "message_bulk_delete")
            and getattr(b.journal, "clear_channels", {}).get(
                getattr(getattr(e.extra, "channel", None), "id", 0), 0
            )
            > time.time()
        ):
            return True
    elif kind in (
        "channel_delete",
        "role_delete",
        "kick",
        "ban",
        "webhook_create",
        "bot_add",
        "role_update",
    ):
        t = time.time()
        key = (e.user_id, kind)
        recent[key] = [v for v in recent[key] if t - v < 60] + [t]
        if (
            len(recent[key]) >= 3
            or kind in ("webhook_create", "bot_add")
            or (
                kind == "role_update"
                and getattr(
                    getattr(e.after, "permissions", None), "administrator", False
                )
            )
        ):
            b.journal.emit(
                "security",
                "Проверить действия",
                str(e.user),
                kind,
                "За минуту  " + str(len(recent[key])),
            )
    return False


async def tick(b, g):
    now = int(time.time())
    for token in list(pending):
        if now > pending[token]["exp"]:
            pending.pop(token, None)
    b.journal.clearing = {
        k: t for k, t in getattr(b.journal, "clearing", {}).items() if t > now
    }
    for key, z in list(cases(b.s).items()):
        if z["active"] and z["end"] and now >= z["end"] and now >= z.get("retry", 0):
            async with gate:
                if not z["active"]:
                    continue
                try:
                    await release(g, key, z)
                except (ValueError, d.HTTPException):
                    z["retry"] = now + 60
                    z["attempts76"] = z.get("attempts76", 0) + 1
                    if z["attempts76"] in (3, 30):
                        b.journal.emit(
                            "discipline",
                            "Отложено снятие наказания",
                            f"Дело №{key}. Проверьте роль бота и присутствие участника. Проверка повторится через минуту.",
                        )
                    b.db.save()
                    continue
                b.db.save()
                b.journal.emit(
                    "discipline",
                    "Наказание завершено",
                    "Дело №" + key,
                    labels[z["kind"]],
                )
                await notify(b, g, key, z, "Срок завершён")
    if b.s.get("daily74") != day(now):
        b.s["daily74"] = day(now)
        b.journal.emit(
            "security",
            "Сводка за 24 часа",
            "Новых дел  "
            + str(sum(z["at"] >= now - 86400 for z in cases(b.s).values())),
            "Активно  " + str(sum(z["active"] for z in cases(b.s).values())),
            "Открытые тикеты  "
            + str(sum(not v["closed"] for v in b.s["cases"].values())),
        )
