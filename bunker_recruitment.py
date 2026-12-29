"""Shared recruitment rules for the public form and Discord modal."""
import hashlib
import json
import re
import time
from urllib.parse import urlsplit

import aiohttp
import bunker_access as access
from bunker_installation import active


def questions(s):
    p = s.get("plus", {})
    return s.get("web_questions") or [
        {"title": p.get("specialty", "Специализация"), "kind": "text", "required": True},
        {"title": p.get("question", "О себе"), "kind": "long", "required": True},
    ]


def status(s, gid, uid):
    uid = str(uid)
    cases = [v for v in s.get("cases", {}).values()
             if v.get("type") == "apply" and str(v.get("u")) == uid]
    rows = access.db().execute(
        "SELECT status,updated FROM clan_applications WHERE clan_gid=? AND applicant_uid=?",
        (str(gid), uid)).fetchall()
    rejected = [int(v.get("finished") or 0) for v in cases
                if v.get("closed") and not str(v.get("signal", "")).startswith("Принят")]
    rejected += [r["updated"] for r in rows if r["status"] == "rejected"]
    hours = int(s.get("plus", {}).get("cooldown", 0))
    last = max(rejected, default=0)
    until = last + hours * 3600 if last and hours else 0
    return dict(pending=any(not v.get("closed") for v in cases) or
                any(r["status"] == "pending" for r in rows),
                cooldown_until=int(until) if until > time.time() else 0)


def check_status(s, gid, uid):
    result = status(s, gid, uid)
    access.check(not result["pending"], "У вас уже есть открытая заявка в этот клан.")
    if result["cooldown_until"]:
        remaining = max(1, (result["cooldown_until"] - int(time.time()) + 59) // 60)
        access.check(False, f"Повторная заявка доступна через {remaining // 60} ч {remaining % 60} мин.")


def custom_answer(row, value):
    if not isinstance(value, str) or len(value) > 500:
        raise ValueError("Ответ до 500 символов · " + row["title"])
    answer = value.strip()
    if not answer and not row["required"]:
        return "—"
    if not answer:
        raise ValueError("Заполните поле · " + row["title"])
    if row["kind"] == "number" and not answer.isdecimal():
        raise ValueError("Введите число · " + row["title"])
    if row["kind"] == "url":
        try:
            p = urlsplit(answer)
            valid = p.scheme in ("https", "http") and p.hostname and not any(c.isspace() for c in answer)
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("Нужна ссылка · " + row["title"])
    return answer


def target(host, gid):
    access.check(isinstance(gid, str) and re.fullmatch(r"[0-9]{15,20}", gid), "Неверный ID клана.")
    profile = access.clan_profile_get(gid)
    access.check(profile and profile["is_public"] and profile["recruiting"], "Набор в клан закрыт.")
    b = getattr(host, "apps", {}).get(int(gid))
    access.check(b and active(b.s, "clan") and access.clan_available(host, gid),
                 "Клан временно недоступен.")
    return b, profile


def form(host, gid, uid):
    b, profile = target(host, gid)
    s = b.s
    p, clan = s.get("plus", {}), s.get("clan", {})
    schema = dict(questions=questions(s), min_age=int(clan.get("age", 16)),
                  min_hours=int(clan.get("hours", 0)), enforce_age=bool(p.get("minimum", False)),
                  blockvac=bool(p.get("blockvac", False)), cooldown=int(p.get("cooldown", 0)))
    revision = hashlib.sha256(json.dumps(schema, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    guild = host.get_guild(int(gid))
    member = guild.get_member(int(uid)) if hasattr(guild, "get_member") else None
    in_roster = str(uid) in getattr(getattr(b, "db", None), "online", {})
    already_member = bool(in_roster and not (member and b.access8.trial(s, member)))
    return dict(**schema, revision=revision, already_member=already_member, **status(s, gid, uid))


async def validate(b, gid, uid, data, schema):
    nick, age, steam = data.get("nick"), data.get("age"), data.get("steam_or_hours")
    access.check(isinstance(nick, str) and 1 <= len(nick.strip()) <= 80, "Укажите игровой ник (до 80 символов).")
    access.check(type(age) is int and 13 <= age <= 99, "Укажите действительный возраст (13–99 лет).")
    access.check(not schema["enforce_age"] or age >= schema["min_age"],
                 f"Минимальный возраст клана — {schema['min_age']} лет.")
    answers = data.get("answers")
    access.check(isinstance(answers, list) and len(answers) == len(schema["questions"]),
                 "Вопросы изменились. Откройте анкету заново.")
    try:
        labeled = [q["title"] + " · " + custom_answer(q, v) for q, v in zip(schema["questions"], answers)]
    except ValueError as exc:
        access.check(False, str(exc))
    access.check(isinstance(steam, str) and 0 < len(steam.strip()) <= 200,
                 "Укажите часы в Rust или ссылку на Steam.")
    steam = steam.strip()
    ops = b.bunker
    try:
        ops.checklist(b.s, uid)
        confirmed = b.s.get("verified9", {}).get(str(uid))
        if ops.islink(steam):
            try:
                details = await ops.steam(steam, int(gid))
            except (aiohttp.ClientError, TimeoutError, KeyError, IndexError, TypeError):
                raise ValueError("Steam не отвечает. Повторите позже или укажите часы вручную.") from None
            sid = details["id"]
            ops.checklist(b.s, uid, sid)
            if confirmed and confirmed != sid:
                raise ValueError("Укажите свой подтверждённый профиль Steam.")
            if any(other != str(uid) and otherid == sid for other, otherid in b.s.get("verified9", {}).items()):
                raise ValueError("Профиль уже привязан. Обратитесь в поддержку.")
            hours = details["hours"]
            access.check(not schema["blockvac"] or (not details["vac"] and not details["game"]),
                         "Нужен открытый Steam без VAC и игровых блокировок.")
            info = f"Steam {sid} · {hours} ч Rust · VAC {details['vac']} · игровых банов {details['game']} · владение {'подтверждено' if confirmed else 'не подтверждено'}"
        else:
            access.check(not schema["blockvac"], "Укажите открытый профиль Steam для проверки блокировок.")
            access.check(bool(re.fullmatch(r"[0-9]{1,6}", steam)), "Введите число часов или ссылку на профиль Steam.")
            hours = int(steam)
            info = f"{hours} ч Rust · указано вручную" + (f" · Steam {confirmed} подтверждён" if confirmed else "")
    except ValueError as exc:
        access.check(False, str(exc))
    access.check(hours >= schema["min_hours"], f"Для вступления нужно {schema['min_hours']} ч в Rust.")
    return "\n".join([f"Ник и возраст · {nick.strip()}, {age}", f"Часы в Rust · {info}", *labeled])


async def submit(host, gid, uid, name, data):
    b, _ = target(host, gid)
    schema = form(host, gid, uid)
    access.check(not schema["already_member"], "Вы уже в составе клана.")
    access.check(data.get("revision") == schema["revision"], "Анкета изменилась. Откройте её заново.")
    check_status(b.s, gid, uid)
    # Discord holds the same lock while creating or deciding a case. Validate Steam
    # outside the lock, then recheck the current rules and pending/cooldown state.
    message = await validate(b, gid, uid, data, schema)
    async with b.answers76.cases:
        access.check(getattr(host,"apps",{}).get(int(gid)) is b and not getattr(b,"busy",False),
                     "Сервер обновляется. Повторно откройте анкету.")
        fresh = form(host, gid, uid)
        access.check(not fresh["already_member"], "Вы уже в составе клана.")
        access.check(fresh["revision"] == schema["revision"], "Анкета изменилась. Откройте её заново.")
        check_status(b.s, gid, uid)
        try:
            b.bunker.checklist(b.s, uid)
        except ValueError as exc:
            access.check(False, str(exc))
        return await access.clan_apply(host, gid, uid, name, message, validated=True)
