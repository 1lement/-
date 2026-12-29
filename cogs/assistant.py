import logging
import os, time, io, asyncio, aiohttp
import discord as d
from ..core.layout import base, has, admin
from ..core.engine import day, lvl

providers = {
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
    "openrouter": (
        "https://openrouter.ai/api/v1/chat/completions",
        "OPENROUTER_API_KEY",
    ),
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "GEMINI_API_KEY",
    ),
    "ollama": ("http://127.0.0.1:11434/v1/chat/completions", ""),
}
modes = [
    "Универсальный",
    "Rust",
    "Игровой рейд",
    "Базы в Rust",
    "Электричество Rust",
    "Моя статистика",
    "Справочник Бункера",
    "Переводчик",
    "Редактор",
    "Программирование",
]
memory = {}
working = set()
lock = asyncio.Lock()
controls = [
    "aimode|Режим",
    "aiforget|Очистить память",
    "aiexport|Скачать диалог",
    "aiclose|Закрыть",
]


def config(s):
    return s.get("core74", ["openai", "gpt-4.1-mini", 30])


def ready(s):
    p, model, limit = config(s)
    key = providers[p][1]
    return not key or bool(os.getenv(key))


def decision(z, now):
    if z.get("warning"):
        return (
            "delete"
            if now >= z["warning"] + 3600
            else "last"
            if now >= z["warning"] + 3300 and not z.get("last")
            else ""
        )
    return "warn" if now >= z["at"] + 600 else ""


def active(z):
    z.update(at=int(time.time()), warning=0, last=False)


async def touch(c, z):
    active(z)
    if mid := z.pop("notice", 0):
        try:
            await c.get_partial_message(mid).delete()
        except d.HTTPException:
            logging.info(
                "Операция пропущена, используется резервный вариант", exc_info=True
            )


async def close(b, g, u, z):
    if u in working:
        return
    c = g.get_channel(z["id"])
    if c:
        if c.category_id != b.s["cats"].get("НЕЙРОСЕТЬ"):
            raise ValueError("Канал перенесён. Проверьте категорию.")
        await c.delete(reason="Bunker74:ai")
    memory.pop(z["id"], None)
    z.update(end=int(time.time()), dirty=int(time.time()))
    b.s["ai"].pop(u, None)
    b.s.setdefault("aiended", []).append(z)
    b.db.save()


async def run(b, i, k, a, x):
    g = i.guild
    s = b.s
    u = str(i.user.id)
    p, model, limit = config(s)
    if k in ("aiadmin", "aiconfig"):
        b.check(admin(i.user))
        if k == "aiconfig":
            b.check(
                x[0] in providers and 1 <= int(x[2]) <= 500 and 0 < len(x[1]) <= 80,
                "Проверьте параметры",
            )
            p, model, limit = s["core74"] = [x[0], x[1], int(x[2])]
        return await b.reply(
            i,
            f"{p} • {model} • {limit} запросов в сутки\n"
            + (
                "Настроено"
                if ready(s)
                else "Задайте переменную " + providers[p][1] + " и перезапустите бота."
            ),
            ["aiconfig|Настроить CORE"],
        )
    b.check(has(s, i.user, base), "CORE доступен составу клана.")
    async with lock:
        pool = s.setdefault("ai", {})
        z = pool.get(u)
        c = g.get_channel(z["id"]) if z else None
        if k == "ai":
            if c:
                return await b.reply(i, "Ваш диалог " + c.mention)
            b.check(ready(s), "CORE ещё не настроен. Обратитесь к штабу.")
            cat = g.get_channel(s["cats"].get("НЕЙРОСЕТЬ", 0))
            b.check(cat, "Выполните обновление в штабе.")
            ow = {
                g.default_role: d.PermissionOverwrite(view_channel=False),
                i.user: d.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True
                ),
                g.me: d.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    attach_files=True,
                    read_message_history=True,
                ),
            }
            c = await g.create_text_channel(
                "core-" + u, category=cat, overwrites=ow, reason="Bunker74:ai"
            )
            pool[u] = z = dict(
                id=c.id,
                owner=u,
                mode=0,
                count=0,
                at=int(time.time()),
                dirty=int(time.time()),
            )
            b.db.save()
            await c.send(
                i.user.mention
                + f" • CORE / {p}. Сообщения и контекст передаются выбранной модели. Администраторы Discord могут видеть канал. Не отправляйте секреты. После предупреждения чат удалится через час.",
                file=await b.file(
                    (
                        6,
                        "CORE",
                        [
                            "Персональный чат",
                            "Память • 20 сообщений",
                            "Пишите без команд",
                        ],
                    )
                ),
                view=b.buttons(*controls),
            )
            return await b.reply(i, "Ваш диалог " + c.mention)
        b.check(
            c and c.id == i.channel_id and u not in working,
            "Чат недоступен или CORE отвечает.",
        )
        if k == "aidelete":
            await b.reply(i, "Закрываю чат.")
            return await close(b, g, u, z)
        await touch(c, z)
        if k == "aiclose":
            return await b.reply(
                i,
                "Канал и диалог будут удалены.",
                ["aidelete|Удалить чат", "aikeep|Продолжить"],
            )
        if k == "aimode":
            if not a:
                return await b.reply(
                    i,
                    "Режим • " + modes[z["mode"]],
                    [f"aimode.{n}|{v}" for n, v in enumerate(modes)],
                )
            z["mode"] = int(a[0])
        if k in ("aiforget", "aimode"):
            memory.pop(c.id, None)
        if k == "aiexport":
            lines = [
                m.author.display_name + " • " + m.content
                async for m in c.history(limit=1000)
                if m.author.id in (g.me.id, i.user.id)
            ]
            return await i.followup.send(
                ephemeral=True,
                file=d.File(
                    io.BytesIO("\n".join(reversed(lines)).encode("utf-8-sig")),
                    filename="CORE.txt",
                ),
            )
        return await b.reply(i, "Сессия активна • " + modes[z["mode"]])


async def message(b, m):
    u = str(m.author.id)
    s = b.s
    c = m.channel
    z = s.get("ai", {}).get(u)
    if not z or z["id"] != c.id:
        return False
    if not has(s, m.author, base) or c.category_id != s["cats"].get("НЕЙРОСЕТЬ"):
        return True
    if u in working:
        await c.send("Дождитесь предыдущего ответа.")
        return True
    working.add(u)
    reserved = False
    try:
        await touch(c, z)
        if not m.content.strip():
            await c.send(
                "Напишите вопрос текстом. Вложения без текста не обрабатываются."
            )
            return True
        p, model, limit = config(s)
        url, key = providers[p]
        usage = s.setdefault("aiquota", {})
        today = day(time.time())
        count = usage.get(u, [None, 0])
        n = count[1] if count[0] == today else 0
        if n >= limit:
            await c.send(
                f"Лимит {limit} запросов исчерпан. Доступ обновится в 00:00 МСК."
            )
            return True
        if not ready(s):
            await c.send(
                "CORE не подключён. Попросите штаб проверить провайдера в настройках CORE."
            )
            return True
        if len(m.content) > 4000:
            await c.send(
                "Разделите вопрос на части по 4000 символов. Запрос не списан."
            )
            return True
        usage[u] = [today, n + 1]
        reserved = True
        b.db.save()
        hist = memory.get(c.id, []) + [dict(role="user", content=m.content[:4000])]
        info = (
            "Ты CORE. Отвечай по-русски. Режим "
            + modes[z["mode"]]
            + ". Не выдавай догадки за факты. Нет прав на действия в Discord. /ai открывает чат. /profile открывает профиль. BP за голос не начисляются в АФК, при муте и в гостевых войсах."
        )
        if z["mode"] == 5:
            q = b.db.user(u)
            info += f" Текущий уровень {lvl(q['xp'])}, XP {q['xp']}, BP {q['bp']}, секунд в голосе {q['sec']}, рейдов {q['raids']}, скрап {q['scrap']}."
        headers = {"Authorization": "Bearer " + os.environ[key]} if key else {}
        async with (
            c.typing(),
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=100)) as client,
        ):
            async with client.post(
                url,
                headers=headers,
                json={
                    "model": model,
                    "messages": [dict(role="system", content=info)] + hist[-20:],
                    "max_tokens": 1200,
                },
                allow_redirects=False,
            ) as resp:
                resp.raise_for_status()
                answer = (await resp.json())["choices"][0]["message"]["content"]
        if not isinstance(answer,str) or not answer.strip():
            raise ValueError()
        answer = answer.strip()[:9000]
        for j in range(0, len(answer), 1900):
            await c.send(
                answer[j : j + 1900],
                allowed_mentions=d.AllowedMentions.none(),
                suppress_embeds=True,
            )
        memory[c.id] = (hist + [dict(role="assistant", content=answer)])[-20:]
        z["count"] += 1
    except asyncio.CancelledError:
        if reserved:
            usage[u] = [today,n]
        raise
    except Exception as exc:
        if reserved:
            usage[u] = [today, n]
        status = getattr(exc, "status", 0)
        why = {
            401: "Провайдер отклонил ключ. Сообщите штабу.",
            403: "Провайдер запретил доступ к модели.",
            404: "Модель не найдена. Штабу нужно проверить её название.",
            429: "Провайдер перегружен или исчерпал квоту. Повторите позже.",
        }.get(
            status,
            "Ответ не получен вовремя. Повторите позже."
            if isinstance(exc, TimeoutError)
            else "CORE не смог доставить ответ. Повторите позже.",
        )
        await c.send(why + " Лимит бота не уменьшен.")
    finally:
        working.discard(u)
        b.db.save()
    return True


async def tick(b, g):
    now = int(time.time())
    s = b.s
    for u, z in list(s.get("ai", {}).items()):
        if z.get("retry76", 0) > now:
            continue
        try:
            if u in working:
                continue
            c = g.get_channel(z["id"])
            if not c:
                if not g.unavailable:
                    await close(b, g, u, z)
                continue
            decision_now = decision(z, now)
            if decision_now == "warn" and now < z.get("check", 0):
                continue
            if now >= z.get("check", 0):
                z["check"] = now + 600
            if decision_now:
                async with lock:
                    if u in working or s["ai"].get(u) != z:
                        continue
                    if decision_now == "delete":
                        latest = [
                            m
                            async for m in c.history(limit=30)
                            if str(m.author.id) == u
                        ]
                        if latest and latest[0].created_at.timestamp() > z["warning"]:
                            await touch(c, z)
                        elif u not in working and decision(z, now) == "delete":
                            await close(b, g, u, z)
                    elif decision_now == "warn":
                        msg = await c.send(
                            f"<@{u}> Вы ещё здесь? Удаление <t:{now + 3600}:R>. Любое ваше сообщение отменит таймер.",
                            allowed_mentions=d.AllowedMentions(
                                users=[d.Object(id=int(u))]
                            ),
                            view=b.buttons("aikeep|Продолжить", "aidelete|Удалить чат"),
                        )
                        if z["at"] <= now - 600:
                            z.update(warning=now, notice=msg.id)
                        else:
                            await msg.delete()
                    else:
                        try:
                            await c.get_partial_message(z["notice"]).edit(
                                content=f"Последнее предупреждение • удаление <t:{z['warning'] + 3600}:R>"
                            )
                        except d.NotFound:
                            logging.info(
                                "Операция пропущена, используется резервный вариант",
                                exc_info=True,
                            )
                        z["last"] = True
                    b.db.save()
        except Exception:
            z["retry76"] = now + 90
            logging.exception("Проверка комнаты CORE")
    for z in list(s.get("ai", {}).values()) + list(s.get("aiended", [])):
        if not z.get("dirty") or not b.journal.enabled("actions"):
            continue
        u = z["owner"]
        msg = await b.journal.post(
            g,
            now,
            "actions",
            "CORE • чат закрыт" if z.get("end") else "CORE • новый чат",
            ["Владелец  " + b.nick(g, u) + " · " + u, "Ответов  " + str(z["count"])],
            previous=z.get("mid"),
        )
        z.update(mid=msg.id, dirty=0)
        if z.get("end") and z in s.get("aiended", []):
            s["aiended"].remove(z)
        b.db.save()
