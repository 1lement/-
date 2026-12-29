from . import plus
from ..core import window as private_window
import discord as d
import logging, time, asyncio
from ..core import access as ac, health

warnings = [
    "Пропуск обязательного сбора",
    "Нарушение радиодисциплины",
    "Оскорбление участника",
    "Игнорирование распоряжения командира",
]
keys = set(
    "warnreason guides extroles setexternal handbook postguide incident review reviewitem refuse refuseok onboarding staffhelp".split()
)
forum_lock = asyncio.Lock()
guides = {
    "Правила клана": "Уважайте союзников. Не публикуйте координаты базы, коды и личные данные. О конфликте сообщите в тикете. Перед выходом на рейд проверьте голос и роль.",
    "Тренировка стрельбы": "Начните с одиночных выстрелов по неподвижной цели. Затем тренируйте короткие очереди в движении и смену укрытий. Сравнивайте точность при одинаковой дистанции.",
    "Оптимизация ПК": "Обновите драйвер видеокарты с сайта производителя. Закройте ненужные оверлеи и фоновые загрузки. Сравните время кадра в одном месте, меняя одну настройку за раз.",
    "Графика для PvP": "Начните с родного разрешения. Уменьшите качество теней и отражений воды, отключите размытие в движении. Проверьте читаемость силуэта и плавность при поворотах.",
    "Радиодисциплина": "Сначала назовите направление и ориентир, затем число противников. Не перебивайте командира. Если связь пропала, проверьте выбранное устройство в настройках Discord.",
}
tips = {
    "Новичку": "В КПП прочитайте устав и нажмите «Подать заявку». Добавьте ссылку Steam. Если нужна помощь, напишите в тикет.",
    "Составу": "Для отпуска откройте «отпуск», укажите срок и дождитесь решения штаба. При тревоге в «сборы» отметьте участие, выберите позицию и зайдите в «Рейд».",
    "Офицеру": "При атаке используйте /raid-alert. Для набора откройте /review, проверьте Steam и выберите специализацию или причину отказа. Выговор на 3/3 снимает клановые роли.",
    "Лидеру": "Начните с /diag. Откройте /staff_roles для подключения существующих ролей. /handbook предложит темы. /factory_reset удаляет объекты из плана.",
}
reasons = [
    "Недостаточно информации в анкете",
    "Не пройдено собеседование",
    "Набор на специализацию закрыт",
    "Не выполнены условия набора",
]


def enabled(b, name):
    cfg = getattr(b, "config", {})
    alias = {
        "postguide": "handbook",
        "extroles": "staff_roles",
        "setexternal": "staff_roles",
        "warnreason": "warn",
        "alarm": "raid-alert",
        "raid": "raid-alert",
        "position9": "raid-alert",
        "ready9": "raid-alert",
        "limits9": "raid-alert",
        "squad": "raid-alert",
        "reviewitem": "review",
        "refuse": "review",
        "refuseok": "review",
        "steam9": "steam",
        "incident": "journal",
        "wipe": "factory_reset",
        "wipeconfirm": "factory_reset",
        "unblack9": "unblacklist",
        "guides": "guide",
        "stats9": "activity",
        "inactive9": "activity",
    }
    section = (
        cfg.get("commands", {})
        .get(alias.get(name, name), {})
        .get("module", ac.module(name))
    )
    if name.startswith("md") or name in ("desk", "lookup", "clearok"):
        section = "moderation"
    return cfg.get("modules", {}).get(section, {}).get("enabled", True)


def guard(b, i, k):
    if not enabled(b, k):
        raise ValueError(
            "Раздел выключен. Попросите владельца проверить manifest.json."
        )
    if not i.guild:
        return
    lvl = ac.level(b.s, i.user)
    if lvl == 3:
        return
    if k in ("steam9",) and not enabled(b, "steam"):
        raise ValueError("Steam выключен. Обратитесь к Лидеру.")
    if (
        ac.trial(b.s, i.user)
        and k
        not in (
            "guides",
            "guide",
            "onboarding",
            "apply",
            "mystatus",
            "withdraw",
            "rules",
            "guestinfo",
            "guestvoice",
            "me",
            "profile",
            "calc",
            "quantity",
            "vote",
            "attendance",
            "list",
            "cup",
            "weekly",
            "mineweek",
            "help",
            "help8",
            "status",
            "steam9",
            "yes8",
            "no8",
        )
        and k in ac.BASIC | {"position9", "squad", "ready9", "vault9"}
    ):
        raise ValueError("Требуется роль Мейн. Откройте /guide.")
    if lvl == 0 and k in ("leave", "vault9"):
        raise ValueError("Гостю доступна подача заявки в КПП. Откройте /guide.")


def register(b):
    for name, k, desc in [
        ("guide", "guides", "Сценарии для вашей роли"),
        ("handbook", "handbook", "Выбрать темы справочника"),
        ("staff_roles", "extroles", "Подключить внешние роли"),
        ("review", "review", "Поток заявок"),
        ("raid-alert", "alarm", "Объявить антирейд"),
        ("raid", "alarm", "Антирейд дома • немедленно оповестить клан"),
        ("apply", "apply", "Заявка на вступление"),
    ]:

        def factory(key):
            async def call(i: d.Interaction):
                await b.handle(i, key)

            return call

        b.tree.command(name=name, description=desc)(factory(k))

    @b.tree.command(name="journal", description="Найти инцидент по коду")
    async def incident(i: d.Interaction, код: str):
        await b.handle(i, "incident", [код])


async def pin(b, c, msg):
    if not callable(getattr(msg, "pin", None)) or getattr(msg, "pinned", False):
        return
    if getattr(getattr(msg, "channel", c), "id", None) != c.id:
        return
    try:
        if hasattr(c, "permissions_for") and not c.permissions_for(c.guild.me).pin_messages:
            logging.info("Нет права закреплять сообщения в канале %s", c.id)
            return
        await msg.pin(reason="БУНКЕР • постоянная панель")
    except (d.HTTPException, OSError, TimeoutError) as exc:
        logging.warning("Панель %s в канале %s опубликована без закрепления: %s (%s)",
                        msg.id, c.id, type(exc).__name__, getattr(exc, "code", None))


async def welcome(b, m, c):
    view = b.buttons(
        f"onboarding.0.{m.guild.id}|Правила и иерархия",
        f"onboarding.1.{m.guild.id}|Коды и общение",
        f"onboarding.2.{m.guild.id}|Проверить микрофон",
    )
    card = health.embed(
        "Добро пожаловать в клан",
        "Ваша стартовая роль — Трайал. Откройте памятку и проверьте голос.",
        "ok",
    )
    for target in (m, c):
        try:
            await target.send(embed=card, view=view)
            if target == m:
                return True
            return False
        except d.HTTPException:
            logging.warning("Не удалось доставить памятку %s", m.id)
    return False


async def queue(b, i, notice=""):
    current = next(
        (
            (key, z)
            for key, z in b.s["cases"].items()
            if z["type"] == "apply" and not z["closed"]
        ),
        None,
    )
    if not current:
        if getattr(i, "message", None) and i.data.get("custom_id", "").startswith(
            "b7:yes8"
        ):
            return await i.edit_original_response(
                embed=health.embed("Набор", notice + "\nЗаявок в очереди нет."),
                view=None,
            )
        return await b.reply(i, notice + "\nЗаявок в очереди нет.")
    key, z = current
    text = f"{notice}\nЗаявка №{key} · <@{z['u']}> · <#{z['c']}>\n" + z.get(
        "summary", "Откройте канал заявки."
    )
    text+=plus.review(b.s,z)
    v = b.buttons(f"reviewitem.{key}|Принять", f"refuse.{key}|Отклонить")
    if (
        getattr(i, "message", None)
        and getattr(i.message.flags, "ephemeral", False)
        and i.data.get("custom_id", "").startswith(
            ("b7:review", "b7:refuse", "b7:yes8")
        )
    ):
        return await i.edit_original_response(embed=health.embed("Набор", text), view=v)
    return await private_window.follow(i,
        ephemeral=True, embed=health.embed("Набор", text), view=v
    )


async def publish_topics(b, g, chosen):
    forum = b.chan(g, "справочник")
    b.check(
        isinstance(forum, d.ForumChannel),
        "Форум не найден. Проверьте /settings и режим сообщества.",
    )
    async with forum_lock:
        existing = b.s.setdefault("topics", {})
        for idx in chosen:
            name = list(guides)[int(idx)]
            if name in existing or any(t.name == name for t in forum.threads):
                continue
            result = await forum.create_thread(name=name, content=guides[name])
            existing[name] = result.thread.id
            b.db.save()


async def assign(b, g, ids):
    chosen = list(dict.fromkeys(map(int, ids)))
    b.check(len(chosen) <= 20, "Можно выбрать до 20 ролей.")
    for uid in chosen:
        r = g.get_role(uid)
        b.check(
            r
            and r != g.default_role
            and not r.managed
            and uid not in ac.all_ids(b.s,set(b.s["roles"])|set(b.s.get("role_links",{}))),
            "Выберите существующую внешнюю роль, кроме @everyone и ролей бота.",
        )
    old = b.s.get("external_roles", [])
    b.s["external_roles"] = chosen
    b.db.save()
    try:
        for key in ("управление", "аналитика", "логи", "модерация", "безопасность"):
            c = b.chan(g, key)
            if not c:
                continue
            for uid in set(old) | set(chosen):
                r = g.get_role(uid)
                if r:
                    ow = c.overwrites_for(r)
                    ow.view_channel = True if uid in chosen else None
                    await c.set_permissions(
                        r,
                        overwrite=None if ow.is_empty() else ow,
                        reason="БУНКЕР • доступ штаба",
                    )
    except Exception:
        b.s["external_roles"] = old
        b.db.save()
        raise
    return f"Роли штаба · {old} → {chosen}"


async def route(b, i, k, args, x, confirmed):
    g = i.guild
    s = b.s
    values = (i.data or {}).get("values", [])
    if k == "warnreason":
        return await b.mod74.prompt(
            b, i, int(args[0]), "warn", warnings[int(values[0])]
        )
    if k == "guides":
        topics = list(tips)[: ac.level(s, i.user) + 1]
        return await b.reply(i, "\n\n".join(f"**{n}**\n{tips[n]}" for n in topics))
    if k == "incident":
        code = x[0].strip().upper()
        b.journal.sql.execute(
            "CREATE TABLE IF NOT EXISTS errors(code TEXT PRIMARY KEY, ts INTEGER, actor INTEGER, operation TEXT, detail TEXT)"
        )
        row = b.journal.sql.execute(
            "SELECT ts,actor,operation,detail FROM errors WHERE code=?", (code,)
        ).fetchone()
        return await b.reply(
            i,
            f"{code} · <t:{row[0]}> · <@{row[1]}> · {row[2]}\n{row[3]}"
            if row
            else "Код не найден. Проверьте номер и срок хранения 14 дней.",
        )
    if k == "onboarding":
        return await b.reply(
            i,
            [
                "Устав находится в КПП. Трайал → Мейн → командование.",
                "Чат «общение» в БУНКЕРЕ. Коды открываются основному составу через сейф.",
                "Discord → Голос и видео → Проверка микрофона. Выберите устройство ввода и проверьте индикатор.",
            ][int(args[0])],
        )
    if k in ("handbook", "extroles"):
        v = d.ui.View(timeout=None)
        if k == "handbook":
            menu = b.console8.menu(
                "postguide",
                [(str(j), t) for j, t in enumerate(guides)],
                "Выберите темы",
            )
            menu.max_values = len(guides)
        else:
            menu = d.ui.RoleSelect(
                custom_id="b7:setexternal",
                placeholder="Роли штаба · заменить весь список",
                min_values=0,
                max_values=20,
            )
        v.add_item(menu)
        return await private_window.follow(i,
            "Выберите нужные пункты. Сохранение после подтверждения.",
            ephemeral=True,
            view=v,
        )
    if k in ("setexternal", "postguide"):
        if not confirmed:
            return await b.console8.ask(
                b,
                i,
                k,
                values,
                "Назначить штабом " + ", ".join(f"<@&{n}>" for n in values)
                if k == "setexternal"
                else "Опубликовать выбранные темы?",
            )
        if k == "setexternal":
            result = await assign(b, g, x)
            health.log(b, g, i.user.id, "Привязка штаба", result)
            return await b.reply(i, result)
        await publish_topics(b, g, x)
        return await b.reply(i, "Справочник обновлён.")
    if k == "review":
        return await queue(b, i)
    key = args[0]
    z = s["cases"].get(key)
    b.check(
        z and not z["closed"] and z["type"] == "apply",
        "Заявка уже рассмотрена. Откройте /review.",
    )
    if k == "reviewitem" and len(args) == 1:
        return await i.edit_original_response(
            view=b.buttons(
                *(f"reviewitem.{key}.{n}|{name}" for n, name in enumerate(b.jobs))
            )
        )
    if k == "refuse":
        v = d.ui.View(timeout=None)
        v.add_item(
            b.console8.menu(
                "refuseok." + key,
                [(str(j), name) for j, name in enumerate(reasons)],
                "Причина отказа",
            )
        )
        return await i.edit_original_response(view=v)
    accept = k == "reviewitem"
    if not confirmed:
        why = b.jobs[int(args[1])] if accept else reasons[int(values[0])]
        return await b.console8.ask(
            b,
            i,
            ".".join([k, *args]),
            [why],
            f"Заявка №{key} · "
            + (
                "Выдать роль Трайал и специализацию "
                if accept
                else "Отклонить и уведомить кандидата · "
            )
            + why,
        )
    async with b.answers76.cases:
        m = g.get_member(int(z["u"]))
        c = g.get_channel(z["c"])
        b.check(
            m and c and not z["closed"] and ac.level(s, m) < 2,
            "Состояние изменилось. Проверьте заявку в /review.",
        )
        b.bunker.checklist(s, z["u"], z.get("steam", {}).get("id"))
        if accept:
            verified = s.get("verified9", {}).get(z["u"])
            b.check(
                not verified or verified == z.get("steam", {}).get("id", verified),
                "Подтверждён другой Steam. Проверьте заявку.",
            )
            roles = [g.get_role(s["roles"][name]) for name in ("Рекрут", x[0])]
            b.check(
                all(r and r.is_assignable() and not r.permissions.value for r in roles),
                "Проверьте роли Трайал и специализации. Они должны быть ниже бота и без общих разрешений.",
            )
            await m.add_roles(*roles, reason="БУНКЕР • набор")
            if b.guests.guest(s, m):
                await m.remove_roles(g.get_role(s["roles"]["Гость"]))
        plus.decision(s,z,accept,i.user.id)
        z.update(
            closed=True,
            operator=i.user.display_name,
            finished=int(time.time()),
            signal="Принят" if accept else x[0],
        )
        if accept:
            b.db.user(z["u"])["joined12"] = z["finished"]
        b.db.save()
        health.log(
            b,
            g,
            i.user.id,
            "Решение по заявке",
            f"Заявка №{key} · {m.display_name} · {z['signal']}",
        )
        if accept:
            await welcome(b, m, c)
        else:
            try:
                await m.send("Заявка отклонена · " + x[0])
            except d.HTTPException:
                await c.send("Заявка отклонена · " + x[0])
        if g.get_channel(z.get("voice", 0)):
            await g.get_channel(z["voice"]).delete()
        await c.edit(name="закрыт-" + key)
    return await queue(b, i, "Решение сохранено.")
