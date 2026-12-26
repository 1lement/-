from ..core import window as private_window
import os
import discord as d
import portal
from ..core import health

prefs = {
    "event": "Сборы",
    "alarm": "Антирейд",
    "join": "Приветствие",
    "leave": "Прощание",
    "level": "Повышение уровня",
    "30": "За 30 минут",
    "10": "За 10 минут",
    "5": "За 5 минут",
}


def enabled(s, uid, kind):
    return (
        s.get("dm_settings", {})
        .get(str(uid), {})
        .get(kind, kind not in ("30", "10", "5"))
    )


async def notifications(b, i, args):
    uid = str(i.user.id)
    s = b.s
    if args:
        kind = args[0]
        b.check(kind in prefs, "Настройка устарела. Снова откройте /notifications.")
        current = enabled(s, uid, kind)
        if args[1] == str(int(current)):
            s.setdefault("dm_settings", {}).setdefault(uid, {})[kind] = not current
            b.db.save()
    view = b.buttons(
        *(
            f"notifications.{k}.{int(enabled(s, uid, k))}|"
            + ("🟢 " if enabled(s, uid, k) else "⚪ ")
            + label
            for k, label in prefs.items()
        )
    )
    embed = health.embed(
        "Личные уведомления",
        "Настройки только для этого сервера. Нажмите на пункт, чтобы переключить его. Напоминания приходят до начала запланированных сборов. Discord может блокировать ЛС после выхода.",
    )
    if args:
        return await i.response.edit_message(embed=embed, view=view)
    return await private_window.respond(i, embed=embed, view=view, ephemeral=True)


async def dashboard(b, i, op):
    g, s = i.guild, b.s
    if op == "home":
        settings = s.get("clan", {})
        text = (
            ("Структура установлена" if s.get("ready") else "Первый запуск")
            + " • "
            + str(g.name)
        )
        text += (
            f"\nРолей привязано  {len(s['roles'])}   /   Каналов  {len(s['channels'])}"
        )
        text += "\nSteam  " + ("подключён" if portal.read(g.id) else "ручная проверка")
        text += "\n\n1. Задайте название и требования к набору.\n2. Для нового сервера выберите создание. Если каналы уже есть, сначала сопоставьте их.\n3. Настройте модули, подключите Steam по желанию и выполните диагностику."
        text += "\n\nКлан  " + settings.get("name", g.name)
        if "COMMUNITY" not in getattr(g, "features", []):
            text += "\n⚠ Включите сообщество в настройках сервера для форума."
        if not getattr(
            getattr(g.me, "guild_permissions", None), "administrator", False
        ):
            text += "\nПрава Administrator не обязательны для безопасного мастера. Проверьте необходимые разрешения и положение роли бота через /setup."
        return await b.reply(
            i,
            text,
            [
                "settings.clan|Профиль клана",
                "settings.recruit|Управление набором",
                "setup.home|Мастер установки",
                "setup.existing|Подключить свои каналы",
                "settings|Роли и каналы",
                "cfg8.modules.0|Модули",
                "settings.steam|Steam",
                "diag|Диагностика",
                "notifications|Мои ЛС",
            ],
        )
    b.check(
        i.user.id == g.owner_id or b.access8.technician(s, i.user),
        "Ключом Steam управляет владелец или технический администратор. Попросите его открыть /settings → Steam.",
    )
    if op == "remove":
        return await b.reply(
            i,
            "Отключить проверку Steam для этого сервера? Ключ будет удалён с хоста.",
            ["settings.disconnect|Да, отключить", "settings.steam|Отмена"],
        )
    if op == "disconnect":
        portal.revoke(g.id)
        portal.path(g.id).unlink(missing_ok=True)
    key = portal.read(g.id)
    body = (
        "Ключ сохранён для этого сервера."
        if key
        else "Проверка часов вручную. Подключение Steam необязательно."
    )
    if op == "check":
        body = (
            "Steam ответил успешно."
            if key and await portal.valid(key)
            else "Ключ не подтверждён. Проверьте ключ и доступность Steam."
        )
    v = b.buttons(
        "settings.link|Подключить или заменить",
        "settings.check|Проверить",
        "settings.remove|Отключить",
        "settings.home|Назад",
    )
    v.add_item(
        d.ui.Button(label="Получить ключ", url="https://steamcommunity.com/dev/apikey")
    )
    if op == "link":
        v.add_item(
            d.ui.Button(
                label="Открыть защищённую форму",
                url=portal.issue(
                    g,
                    i.user,
                    lambda: b.access8.technician(b.s, g.get_member(i.user.id)),
                ),
            )
        )
        body += "\nПерсональная ссылка действует 5 минут. Не пересылайте её. После сохранения нажмите «Проверить»."
    await private_window.follow(i,
        embed=health.embed("Steam • интеграция", body), view=v, ephemeral=True
    )


class Profile(d.ui.Modal):
    def __init__(self, b, g):
        super().__init__(
            title="Клан и условия набора", custom_id="b8form:settings.clan"
        )
        cfg = b.s.get("clan", {})
        for key, label, value, limit in [
            ("name", "Название", g.name, 60),
            ("tag", "Тег", "RUST", 12),
            ("age", "Возраст в объявлении", 16, 2),
            ("hours", "Минимум часов в Rust", 1000, 6),
            ("note", "Условия и расписание вайпов", "Микрофон", 100),
        ]:
            self.add_item(
                d.ui.TextInput(
                    label=label,
                    default=str(cfg.get(key, value))[:limit],
                    max_length=limit,
                    required=key!="note",
                )
            )


async def profile(b, i, x):
    b.check(
        len(x) == 5
        and all(v.strip() for v in x[:4])
        and x[2].isdecimal()
        and x[3].isdecimal()
        and 13 <= int(x[2]) <= 99
        and int(x[3]) <= 200000,
        "Неверные условия. Заполните все поля, укажите возраст 13–99 и число часов от 0 до 200000.",
    )
    b.s["clan"] = dict(b.s.get('clan',{}),
        name=x[0][:60], tag=x[1][:12], age=int(x[2]), hours=int(x[3]), note=x[4][:100]
    )
    b.db.save()
    import bunker_access
    bunker_access.set_recruitment(i.guild.id,x[0][:60],bunker_access.recruitment_open(i.guild.id),b.s['clan'])
    await b.reply(
        i,
        "Профиль сохранён. Возраст проверяет штаб, часы проверяются по Steam или со слов кандидата.",
        ["settings.home|К установке"],
    )


class RecruitmentText(d.ui.Modal):
    def __init__(self,b,g):
        super().__init__(title="Оформление набора",custom_id="b8form:settings.recruittext")
        from bunker_config import clan_settings
        cfg=clan_settings(b.s,g)
        for key,label,limit in (("title","Заголовок открытого набора",60),("text","Текст открытого набора",250),("closed_title","Заголовок закрытого набора",60),("closed_text","Текст закрытого набора",250),("apply_label","Кнопка подачи заявки",60)):
            self.add_item(d.ui.TextInput(label=label,default=cfg[key],max_length=limit,
                required=key in ("title","closed_title","apply_label"),style=d.TextStyle.paragraph if key in ("text","closed_text") else d.TextStyle.short))


async def recruitment(b,i,args,x=None):
    import bunker_access as licenses
    from bunker_config import clan_settings
    g=i.guild
    cfg=clan_settings(b.s,g)
    if args in (['open'],['close']):
        licenses.set_recruitment(g.id,cfg['name'],args==['open'])
    elif args==['text']:
        b.check(x and len(x)==5 and all(v.strip() and len(v)<=60 for v in (x[0],x[2],x[4])) and all(len(v)<=250 for v in (x[1],x[3])),"Проверьте текст панели.")
        b.s['clan']={**b.s.get('clan',{}),**dict(zip(('title','text','closed_title','closed_text','apply_label'),[v.strip() for v in x]))}
        b.s['rev8']=b.s.get('rev8',0)+1
        b.db.save()
    cfg=clan_settings(b.s,g)
    return await b.reply(i,"**"+cfg['name']+"** · "+("Набор открыт" if cfg['recruiting'] else "Набор закрыт")+"\nПанели обновляются автоматически.",[
        "settings.clan|Возраст, часы, название", "settings.recruittext|Текст панели",
        "settings.recruitclose|Закрыть набор" if cfg['recruiting'] else "settings.recruitopen|Открыть набор",
        "settings.home|К установке"])
