from ..core import window as private_window
from ..core import health as health8

"""Private replies and application states."""

import asyncio, logging, time, sqlite3
import discord as d

cases = asyncio.Lock()

no_access = {
    "guestyes": "Не удалось проверить гостевой вход. Откройте актуальные правила.",
    "guest": "Гостевой вход недоступен. Проверьте статус роли через /status.",
    "rates": "Изменять тарифы может только администратор.",
    "wipe": "Сброс доступен только владельцу сервера.",
    "wipeconfirm": "Подтверждение сброса недействительно. Начните заново через /reinstall.",
    "aiadmin": "Настройки CORE доступны администратору.",
    "aiconfig": "Проверьте провайдера, название модели и лимит от 1 до 500.",
    "logmode": "Менять режим журнала может администратор.",
    "mark": "Штаб может отметить приглашённого только после начала открытого сбора.",
    "exempt": "Проверьте номер открытого сбора и ID приглашённого.",
    "accept": "Заявка уже обработана или вам недоступно это решение.",
    "adjust": "Корректировать BP может администратор для действующего участника.",
    "answer": "Диалог закрыт или принадлежит другому участнику.",
    "ai": "Для чата CORE необходима роль состава.",
    "newcup": "Турнир создаёт штаб. Для участия откройте «турниры».",
    "refresh": "Панели может обновить штаб.",
    "snapshot": "Для создания снимка нужны права администратора.",
}
numbers = {
    "leave": "Укажите число дней отпуска от 1 до 30.",
    "quantity": "Введите количество целей от 1 до 100.",
    "rates": "Укажите три целых числа — BP, лимит часов и число участников.",
    "limit": "Укажите лимит от 0 до 99. Ноль снимает ограничение.",
    "bit": "Введите целое число в кбит/с.",
    "create": "Проверьте длительность и число мест. Оба значения должны быть целыми числами.",
    "adjust": "Проверьте ID и величину изменения BP, например +10 или -5.",
}


def reason(k, err):
    if isinstance(err, ValueError):
        msg = str(err)
        if msg.startswith("invalid literal"):
            return numbers.get(
                k, "Введите числовой ID без упоминания, пробелов и других символов."
            )
        if msg.startswith(
            ("time data", "unconverted data", "day is out", "month must", "hour must")
        ):
            return "Проверьте дату и время по Москве. Формат ДД.ММ.ГГГГ ЧЧ:ММ."
        if msg and msg not in ("Нет доступа или действие устарело", "Недоступно"):
            return msg[:450]
        if k.startswith("md"):
            return "Проверьте полномочия, иерархию ролей и актуальность дела. Откройте /moderation заново."
        return no_access.get(
            k,
            "Эта операция недоступна с текущей ролью или панель уже устарела. Проверьте /status.",
        )
    if isinstance(err, d.Forbidden):
        if getattr(err, "code", 0) == 50007:
            return "Discord не принимает личные сообщения. Разрешите ЛС от участников этого сервера и повторите."
        if k in ("guestyes", "job", "guestremove"):
            return "Discord запретил изменение ролей. Штабу нужно проверить право управления ролями и положение роли бота."
        if k in ("apply", "report", "anon", "idea", "leave", "interview"):
            return "Нет доступа к созданию канала или отправке сообщений. Проверьте статус через /status, прежде чем повторять."
        if k in ("clear", "clearok"):
            return "Нужны права на чтение истории и управление сообщениями. Проверьте, какие сообщения остались."
        return "Discord отказал боту в доступе. Штабу нужно проверить права в этом канале и положение роли бота."
    if isinstance(err, (KeyError, IndexError, d.NotFound)):
        return "Запись, сообщение или канал больше не найдены. Откройте актуальную панель или /status."
    if isinstance(err, sqlite3.Error):
        return "База временно недоступна. Сохранение не подтверждено. Не повторяйте операцию до проверки штабом."
    if isinstance(err, d.HTTPException) and err.status == 429:
        return "Discord ограничил частоту запросов. Подождите и проверьте результат через /status."
    if isinstance(err, (TimeoutError, OSError, d.HTTPException)):
        return "Не удалось получить подтверждение от Discord. Проверьте результат перед повтором."
    return "Не удалось подтвердить результат. Проверьте /status и передайте код штабу."


def explanation(text, code):
    cause, _, tip = text.strip().partition(". ")
    if not tip.strip():
        tip = "Откройте /status и проверьте свою роль. Если нужна помощь, отправьте штабу код ниже и название действия."
    return (
        "**1. Что произошло**\n" + cause.rstrip(".") + "."
        + "\n**2. Как исправить**\n" + tip.strip()
        + "\n\n**Код для штаба**  `" + code + "`"
    )


async def error(b, i, k, exc):
    text = reason(k, exc)
    from ..core import incidents

    code = incidents.record(b, i, k, exc)
    msg = explanation(text, code)
    text += " · " + code
    if not isinstance(exc, ValueError):
        ref = str(getattr(i, "id", time.time_ns()))[-8:]
        logging.error(
            "Запрос %s · %s", ref, k, exc_info=(type(exc), exc, exc.__traceback__)
        )
        text += f" Код {ref}."
        try:
            b.journal.emit(
                "actions",
                "Не удалось подтвердить действие",
                f"Код {ref} · {k} · {type(exc).__name__}",
            )
        except Exception:
            logging.exception("Журнал недоступен")
    if not isinstance(exc, ValueError) or any(
        t in text.lower()
        for t in ("не найден", "недоступ", "восстановите", "выдайте", "не хватает прав")
    ):
        if i.guild and (
            not isinstance(exc, ValueError)
            or k in ("alarm", "apply", "guestyes", "guest", "create", "upgrade")
        ):
            try:
                await health8.alert(
                    b, i.guild, k, text, "Проверьте /diag и привязки через /settings."
                )
            except Exception:
                logging.exception("Не удалось уведомить штаб")
    if isinstance(i, d.Interaction) or hasattr(i, "extras"):
        kw = dict(
            embed=health8.embed(
                "Сейф сохранён" if k=="vault9" and i.extras.get("vault_saved") else "Действие не завершено",
                msg,
                "warn" if isinstance(exc, ValueError) else "error",
            ),
            ephemeral=True,
        )
        try:
            if i.response.is_done():
                await private_window.follow(i, **kw)
            else:
                await private_window.respond(i, **kw)
        except Exception:
            logging.exception("Доставка ответа Discord")
    elif i.response.is_done():
        await b.reply(i, text)
    else:
        await private_window.respond(i, text, ephemeral=True)


def latest(s, u, kind):
    return next(
        (
            (num, z)
            for num, z in reversed(s["cases"].items())
            if z["u"] == u and z["type"] == kind
        ),
        None,
    )


async def status(b, i, u):
    s = b.s
    g = i.guild
    member = b.has(s, i.user, b.base)
    guest = b.guests.guest(s, i.user)
    lines = [
        "**Мой статус**",
        "Состав клана" if member else "Гостевой доступ" if guest else "Новичок",
    ]
    opts = ["me|Профиль", "mineweek.0|Моя явка"] if member else []
    case = latest(s, u, "apply")
    if case:
        num, z = case
        lines.append(f"Заявка №{num} · {z['signal']}")
        if z["signal"] == "Собеседование":
            lines.append(
                "Штаб открыл голосовой канал. Подключитесь по ссылке ниже, когда будете готовы."
            )
        if z["signal"] == "Закрыто" and not member:
            lines.append(
                "Рассмотрение завершено. Если нужна новая заявка, нажмите кнопку ниже."
            )
        if not z["closed"]:
            for field in ("c", "voice"):
                c = g.get_channel(z.get(field, 0))
                if c and c.permissions_for(i.user).view_channel:
                    lines.append(c.mention)
                elif field == "c" and not c:
                    lines.append("Канал заявки недоступен. Сообщите номер штабу.")
            opts.append("withdraw." + num + "|Отозвать заявку")
    if not member and (not case or case[1]["closed"]):
        opts.append("apply|Подать заявку")
    if not member and s.get("guest73"):
        opts.append("guest|Гостевая зона")
    for num, z in s["cases"].items():
        if z["u"] == u and not z["closed"] and z["type"] != "apply":
            lines.append(f"Обращение №{num} · {z['signal']}")
    if member:
        for key, e in s["events"].items():
            if e["closed"]:
                continue
            if u in e["votes"] or u in e["invited"]:
                lines.append(
                    f"Сбор №{key} · {b.events76.status(e, u)} · {e['seconds'].get(u, 0) // 60} мин"
                )
    return await b.reply(i, "\n".join(lines), opts)


async def withdraw(b, i, u, args):
    key = args[0]
    z = b.s["cases"].get(key)
    b.check(
        z and z["type"] == "apply" and z["u"] == u and not z["closed"],
        "Открытая заявка не найдена. Проверьте /status.",
    )
    if len(args) == 1:
        return await b.reply(
            i,
            "Отозвать заявку №" + key + "? Штаб больше не сможет её принять.",
            [f"withdraw.{key}.yes|Да, отозвать", "mystatus|Оставить заявку"],
        )
    z.update(closed=True, signal="Отозвана автором", finished=int(time.time()))
    b.db.save()
    c = i.guild.get_channel(z["c"])
    if c:
        try:
            await c.send("Заявка №" + key + " отозвана автором.")
            await c.set_permissions(i.user, overwrite=None, reason="Заявка отозвана")
        except d.HTTPException:
            logging.exception("Закрытие доступа к заявке")
    room = i.guild.get_channel(z.get("voice", 0))
    if room:
        try:
            await room.delete(reason="Собеседование отменено кандидатом")
        except d.HTTPException:
            logging.exception("Закрытие собеседования")
    return await b.reply(
        i, "Заявка отозвана. Вы можете подать новую.", ["mystatus|Мой статус"]
    )


async def deliver(b, g, key, z):
    if z["closed"] or not z.get("delivery") or time.time() < z.get("retry", 0):
        return
    c = g.get_channel(z["c"])
    try:
        if not c:
            raise LookupError("Канал обращения отсутствует")
        data = z["delivery"]
        marker = f"Обращение №{key} · "
        previous = None
        if z.get("retry"):
            async for msg in c.history(limit=30):
                if msg.author.id == g.me.id and msg.content.startswith(marker):
                    previous = msg
                    break
        msg = previous or await c.send(
            marker + data["text"],
            view=b.buttons(*data["buttons"]),
            allowed_mentions=d.AllowedMentions.none(),
        )
        z["message"] = msg.id
        z.pop("delivery", None)
        z["signal"] = "На рассмотрении"
    except Exception:
        logging.exception("Доставка обращения %s", key)
        if not z.get("retry"):
            b.journal.emit(
                "actions",
                "Обращение ожидает доставки",
                "№" + key + " · проверьте канал и права бота",
            )
        z["retry"] = int(time.time()) + 90
        z["signal"] = "Задержка доставки в штаб"
    b.db.save()


async def retry(b, g):
    for key, z in list(b.s["cases"].items()):
        if z.get("delivery") and not z["closed"] and time.time() >= z.get("retry", 0):
            async with cases:
                await deliver(b, g, key, z)
