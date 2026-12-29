"""Permissions for a single isolated guild context."""

from pathlib import Path
import os, logging, time, asyncio
from collections import OrderedDict
import discord as d
from bunker_roles import TECH, technician, ids as role_ids, union as all_ids, matches, decision, refresh

state = {}
owner = 0


def bind(s):
    global state, owner
    state = s
    owner = 0


def leader(m, s=None):
    if s is None:
        s = state
    g = getattr(m, "guild", None)
    if not g or getattr(m, "bot", False) or (s.get("guild") and s["guild"] != g.id):
        return False
    if m.id == g.owner_id:
        return True
    return s.get("guild") == g.id and matches(s,m,["Лидер"])


def privileged(s, m):
    return leader(m,s) or technician(s,m)


def external_ids(s):
    return set(s.get("external_roles", [])) | {
        s["roles"][name]
        for name in ("Заместитель", "Командир", "Модератор", "Куратор")
        if name in s.get("roles", {})
    }


def external(s, m):
    if getattr(m,"bot",False) or (s.get("guild") and getattr(getattr(m,"guild",None),"id",s["guild"])!=s["guild"]):
        return False
    return any(r.id in external_ids(s) for r in getattr(m, "roles", []))


def raid_lead(s, m):
    return matches(s,m,["Рейд-лидер"])


def radio_operator(s, m):
    if not getattr(m, "guild", None) or m.guild.id != s.get("guild") or getattr(m, "bot", False):
        return False
    if privileged(s, m) or getattr(getattr(m, "guild_permissions", None), "administrator", False):
        return True
    extra = set(s.get("radio_settings", {}).get("operators", []))
    if any(str(r.id) in extra for r in m.roles):
        return True
    override = decision(s, m, "comms_lock")
    return bool(override if override is not None else raid_lead(s, m) or level(s, m) >= 2)


def radio_protected(s, m):
    extra = set(s.get("radio_settings", {}).get("protected", []))
    return (getattr(m, "bot", False) or level(s, m) >= 2 or raid_lead(s, m)
            or getattr(getattr(m, "guild_permissions", None), "administrator", False)
            or any(str(r.id) in extra for r in getattr(m, "roles", ())))


def trial(s, m):
    return (
        level(s, m) == 1
        and not raid_lead(s, m)
        and not matches(s,m,["Основа"])
    )


def level(s, m):
    if leader(m, s) or technician(s, m):
        return 3
    if (
        not getattr(m, "guild", None)
        or getattr(m, "bot", False)
        or m.guild.id != s.get("guild")
    ):
        return 0
    if external(s, m) or matches(s,m,["Заместитель", "Командир", "Куратор", "Модератор", "Офицер"]):
        return 2
    if matches(s,m,["Основа", "Рейд-лидер", "Рекрут"]):
        return 1
    return 0


LEAD = set(
    "setup reinstall settings diag diagnostic repair backup admin8 cfg8 choose8 save8 bind8 toggle8 upgrade wipe wipeconfirm snapshot logmode aiadmin aiconfig rates adjust security mdguard mdwords mdaccess mdlock mdpolicy lock unlock".split()
)
STAFF = set(
    "role8 formats create alarm stop cancel extend recall mark exempt refresh evarchive evdetail evtrail evexport evfind newcup cups interview accept job approve deny answer guests guestblock guestfree guestremove desk lookup record journal clear clearok moderation history case slowmode warn mute unmute voicemute voicefree kickstaff banstaff tempban unbanstaff Открыть_досье".split()
)
BASIC = set(
    "me profile vote list attendance weekly mineweek equip shop preview calc quantity archive log place table top daily leave back ai aimode aiexport aikeep aidelete aiforget play pause silence cup".split()
)
modules = {
    "heal9": "Восстановление структуры",
    "voice": "Приватные комнаты",
    "music": "Музыка",
    "core": "ИИ CORE",
    "cups": "Турниры",
    "events": "Новые сборы",
    "wipe_center": "WIPE CENTER",
    "tickets": "Новые обращения",
    "guests": "Гостевой вход",
    "welcome": "Приветствия",
}


def module(k):
    if k in ("ai", "aimode", "aiadmin", "aiconfig"):
        return "core"
    if k in ("play", "pause"):
        return "music"
    if k in ("guest", "guestyes", "guestvoice"):
        return "guests"
    if k in ("apply", "idea", "anon", "report", "leave", 'support'):
        return "tickets"
    if k in ("wipe_ready", "wipe_plan"):
        return "wipe_center"
    if k in ("create", "alarm", "formats"):
        return "events"
    if k in ("newcup", "cup", "cups"):
        return "cups"
    return None


blocked=set()

def enabled(s, key):
    from bunker_installation import module_enabled
    return module_enabled(s, key, blocked)


def required(k, args=()):
    if k in ("handbook", "postguide", "extroles", "setexternal", "incident"):
        return 3
    if k in ("warnreason", "review", "reviewitem", "refuse", "refuseok", "staffhelp"):
        return 2
    if k in (
        "undo9",
        "full_setup",
        "maintenance",
        "black9",
        "unblack9",
        "season9",
        "restore9",
    ):
        return 3
    if k in ("comms_lock", "activity", "limits9", "inactive9"):
        return 2
    if k in ("steam9", "squad", "ready9", "position9", "stats9", "vault9"):
        return 1
    if k in LEAD or (k == "journal" and args and args[0] != "check"):
        return 3
    if k in STAFF or k.startswith("md") and k != "mdappeal":
        return 2
    return 1 if k in BASIC else 0


def binding(s, g):
    if not s.get("guild"):
        return "База не привязана к серверу. Владельцу нужно открыть /diag и /repair. Не запускайте сброс."
    if s["guild"] != g.id:
        return "Эта база от другого сервера. Остановите копию и проверьте папку data рядом с START.bat."
    return ""


def visible(s, i, item):
    key, *args = item.split("|",1)[0].split(".")
    try:
        authorize(s, i, key, args)
        return True
    except ValueError:
        return False


def authorize(s, i, k, args=()):
    if not i.guild:
        if k not in ("answer", "mdappeal", "onboarding"):
            raise ValueError(
                "Команда доступна на сервере. Откройте её в Discord-сервере клана."
            )
        return
    if getattr(getattr(i.user,"guild",None),"id",i.guild.id) != i.guild.id:
        raise ValueError("Участник другого сервера.")
    lvl = level(s, i.user)
    from bunker_installation import COMMAND_SECTION, SECTIONS, active
    section = COMMAND_SECTION.get(k)
    if k in ("invite","transfer"):
        cid = getattr(getattr(i,"channel",None),"id",getattr(i,"channel_id",None))
        if s.get("rooms",{}).get(str(cid),{}).get("guest"):
            section = "guests"
    # Existing cases keep their author/staff checks in support.route.
    existing = k == 'support' and args and args[0] in (
        'existing','mine','history','queue','detail','add','reply','quick','score','archive',
        'adminclose','admincommit','stateask','state','commit','abort')
    if section and not active(s, section) and not existing:
        raise ValueError(f'В веб-панели откройте «Модули» и подключите раздел «{SECTIONS[section][0]}».')
    # A guild owner may bypass role restrictions, but never a platform licence.
    # Keep cleanup actions such as stopping music or exporting/deleting AI data accessible.
    paid = section if k in ("invite", "transfer") else module(k)
    if paid in blocked:
        raise ValueError("Модуль недоступен по тарифу BUNKER. Обратитесь к поддержке.")
    if paid and not existing and not enabled(s, paid):
        raise ValueError('Модуль отключён. Владелец может изменить выбор в /setup или /settings.')
    if k in ("help", "help8"):
        return
    msg = binding(s, i.guild)
    if msg and k not in (
        "full_setup",
        "diag",
        "diagnostic",
        "mystatus",
        "status",
        "repair",
        "settings",
        "setup",
        "toggle8",
        "cfg8",
        "choose8",
        "save8",
        "bind8",
        "yes8",
        "no8",
    ):
        raise ValueError(msg)
    if msg and s.get("guild") and k not in ("diag", "diagnostic", "mystatus", "status"):
        raise ValueError(msg)
    need = required(k, args)
    if (k == "support" and args and
            (args[0] in ("adminclose","admincommit") or
             (args[0]=="stateask" and len(args)>2 and args[2]=="5"))
            and not getattr(i.user,"bot",False)
            and (i.user.id==i.guild.owner_id or getattr(getattr(i.user,"guild_permissions",None),"administrator",False))):
        return
    if k == "comms_lock":
        if radio_operator(s, i.user):
            return
        raise ValueError("Нужна роль Лидера, коллера, штаба или разрешённая роль радиодисциплины.")
    override = decision(s, i.user, k)
    if override is False:
        raise ValueError("Роль не даёт доступа к этому действию. Проверьте матрицу полномочий.")
    if k in ("newcup","cups","cup"):
        if getattr(getattr(i.user,"guild_permissions",None),"administrator",False):
            return
        cup=s.get("cup") or {}
        if k in ("cup","cups") and str(i.user.id) in [cup.get("host"),*cup.get("judges",[])]:
            return
    if override and need < 3 and not (k == "journal" and args and args[0] != "check"):
        return
    if lvl == 3:
        return
    if k == "alarm" and raid_member(s, i):
        return
    if raid_lead(s, i.user) and k in (
        "alarm",
        "formats",
        "create",
        "comms_lock",
        "limits9",
    ):
        return
    if (
        trial(s, i.user)
        and k in BASIC
        and k
        not in (
            "me",
            "profile",
            "calc",
            "quantity",
            "weekly",
            "mineweek",
            "leave",
            "back",
            "play",
            "pause",
            "silence",
            "shop",
            "preview",
            "equip",
            "daily",
            "log",
            "vote",
            "list",
            "attendance",
            "top",
            "table",
            "place",
            "cup",
            "archive",
        )
    ):
        raise ValueError("Команда для основного состава. Откройте /guide.")
    if lvl < need:
        raise ValueError(
            {
                3: "Только Лидер может менять эти настройки. Обратитесь к Лидеру или владельцу сервера.",
                2: "Действие доступно штабу. Попросите Лидера проверить ID вашей должности.",
                1: "Нужна роль состава. Откройте /status или подайте заявку в КПП.",
            }[need]
        )


hot = set(
    "apply report idea anon leave job approve deny interview guestyes adjust rates mark exempt equip create alarm newcup transfer delete ban kick mdconfirm clearok upgrade wipeconfirm stop cancel snapshot backup".split()
)
locks = [asyncio.Lock() for _ in range(97)]


def raid_member(s, i):
    return (getattr(i, "type", None) == d.InteractionType.application_command
            and (i.data or {}).get("name") == "raid"
            and not getattr(i.user, "bot", False)
            and matches(s, i.user, ["Основа"]))


def gate(k, uid):
    group = (
        "economy"
        if k in ("adjust", "equip", "mdconfirm", "rates", "clearok")
        else "rooms"
        if k in ("transfer", "delete", "ban", "kick")
        else "event"
        if k in ("create", "alarm", "stop", "cancel", "mark", "exempt")
        else (uid, k)
    )
    return locks[hash(group) % len(locks)]


recent = OrderedDict()


def cool(uid, k, args, now=None):
    if k not in hot:
        return
    t = time.monotonic() if now is None else now
    key = (uid, k, tuple(args))
    if t < recent.get(key, -1):
        raise ValueError(
            "Запрос уже принят. Подождите две секунды и проверьте результат через /status."
        )
    recent[key] = t + 2
    recent.move_to_end(key)
    while len(recent) > 4096:
        recent.popitem(last=False)


names = dict(
    view_channel="Просмотр канала",
    send_messages="Отправка сообщений",
    read_message_history="История сообщений",
    manage_channels="Управление каналами",
    manage_roles="Управление ролями",
    connect="Подключение",
    speak="Разговор",
    stream="Видео",
    attach_files="Вложения",
    manage_messages="Удаление сообщений",
    administrator="Администратор",
    view_audit_log="Журнал аудита",
    move_members="Перемещение",
    mute_members="Отключение микрофона",
    deafen_members="Отключение звука",
    send_messages_in_threads="Ответы в ветках",
    create_instant_invite="Приглашения",
    mention_everyone="Массовые упоминания",
    add_reactions="Реакции",
    embed_links="Встраивание ссылок",
    kick_members="Исключение",
    ban_members="Блокировка",
    manage_guild="Настройки сервера",
    use_voice_activation="Голосовая активация",
    use_application_commands="Команды приложений",
    priority_speaker="Приоритет голоса",
    create_public_threads="Публичные ветки",
    create_private_threads="Приватные ветки",
    manage_threads="Управление ветками",
    moderate_members="Тайм-аут",
    manage_webhooks="Вебхуки",
)


def changes(e):
    role = e.action.name.startswith("role_")

    def state(delta):
        res = {}
        for field, mode in (
            [("permissions", "Вкл.")]
            if role
            else [("allow", "Разрешено"), ("deny", "Запрещено")]
        ):
            value = getattr(delta, field, None)
            if value is None and "update" in e.action.name:
                value = getattr(e.after if delta is e.before else e.before, field, None)
            for key, yes in value or []:
                if yes:
                    res[key] = mode
        return res

    a, b = state(e.before), state(e.after)
    default = "Выкл." if role else "Наследуется"
    return [
        names.get(key, key.replace("_", " "))
        + "  "
        + a.get(key, default)
        + " → "
        + b.get(key, default)
        for key in sorted(a.keys() | b.keys())
        if a.get(key) != b.get(key)
    ]
