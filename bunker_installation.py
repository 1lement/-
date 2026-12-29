"""Non-destructive setup policy shared by the wizard and runtime checks."""

import secrets
import time

# Discord permission bits. Deliberately excludes Administrator (bit 3).
# Includes the standard moderation and voice tools, not unrelated account scopes.
INVITE_BITS = (0,1,2,4,5,7,8,10,11,13,14,15,16,17,18,20,21,22,23,24,27,28,29,33,34,35,36,38,40,51)
INVITE_PERMISSIONS = sum(1 << bit for bit in INVITE_BITS)
CREATE_PERMISSIONS = ('manage_roles','manage_channels','view_channel','send_messages',
    'read_message_history','attach_files','connect','speak','send_messages_in_threads',
    'manage_messages','manage_webhooks','view_audit_log','mute_members','move_members',
    'priority_speaker','mention_everyone','create_instant_invite','embed_links')


def missing_creation_permissions(permissions, selected=None):
    if getattr(permissions,'administrator',False):
        return []
    needed=set(CREATE_PERMISSIONS)
    if selected is not None:
        needed=set("manage_roles manage_channels view_channel send_messages read_message_history attach_files connect speak embed_links".split())
        for key,bits in dict(events="mention_everyone priority_speaker",social="priority_speaker send_messages_in_threads",
                             tickets="manage_webhooks manage_messages",voice="move_members",security="view_audit_log",
                             moderation="manage_messages mute_members",guests="create_instant_invite",clan="send_messages_in_threads").items():
            if key in selected:
                needed.update(bits.split())
    return sorted(name for name in needed if not getattr(permissions,name,False))

SECTIONS = {
    'hq': ('Штаб', ('ШТАБ',)),
    'wipe_center': ('WIPE CENTER', ('УВЕДОМЛЕНИЯ',)),
    'updates': ('Обновления бота', ('ШТАБ',)),
    'clan': ('Клан и набор', ('КПП', 'ШТАБ', 'СОБЕСЕДОВАНИЯ', 'ТИКЕТЫ')),
    'events': ('Сборы и уведомления', ('УВЕДОМЛЕНИЯ','БУНКЕР')),
    'tickets': ('Поддержка', ('ПОДДЕРЖКА', 'ТИКЕТЫ', 'ШТАБ')),
    'progress': ('Профиль, рейтинг и контракты', ('ПРОГРЕСС', 'БУНКЕР', 'ТИКЕТЫ', 'ШТАБ')),
    'social': ('Общение и голосовые каналы', ('БУНКЕР',)),
    'voice': ('Приватные комнаты', ('БУНКЕР', 'ПРИВАТЫ')),
    'moderation': ('Модерация и управление', ('ШТАБ',)),
    'security': ('Сейф и аудит', ('ОСНОВНОЙ СОСТАВ', 'ЛОГИ И АУДИТ', 'ШТАБ')),
    'welcome': ('Приветствия', ('ПРОГРЕСС',)),
    'core': ('ИИ CORE (Pro)', ('НЕЙРОСЕТЬ',)),
    'music': ('Музыка (Pro)', ('БУНКЕР',)),
    'cups': ('Турниры (Pro)', ('УВЕДОМЛЕНИЯ',)),
    'automation': ('Автоматизации (Pro)', ('ШТАБ',)),
    'guests': ('Гостевая зона', ()),
}

SECTION_MODULE = {k:k for k in ('core','music','cups','guests','voice','events','wipe_center','tickets','welcome','automation')}
CHANNELS = {
    'wipe_center': {'вайпы'},
    'hq': {'управление'}, 'updates': {'обновления'},
    'clan': {'вступить-в-клан','устав','справочник','управление'},
    'events': {'сборы','мейн','База','Рейд'},
    'tickets': {'тикеты','очередь','управление'},
    'progress': {'профиль','рейтинг','контракты','отпуск','консоль','аналитика'},
    'social': {'общение','медиа','База','Рейд','АФК'},
    'voice': {'Создать'},
    'moderation': {'модерация','управление'},
    'security': {'основной-чат','сдача-фарма','сейф-кодов','логи','безопасность','управление'},
    'welcome': {'консоль'},
    'core': {'терминал'}, 'music': {'Музыка'}, 'cups': {'турниры'},
    'automation': {'управление'}, 'guests': {'гостевое-общение','Гостевой вход'},
}
REQUIRED = {
    'wipe_center': {'channels':('вайпы',)},
    'hq': {'channels':('управление',)}, 'updates': {'channels':('обновления',)},
    'clan': {'channels':('вступить-в-клан','управление'), 'cats':('СОБЕСЕДОВАНИЯ',),
             'roles':('Рекрут','Основа','Офицер','Рейд-лидер','Комбатер','Билдер','Электрик / Трубач','Сортировщик','Фермер / Крафтер','Пилот')},
    'events': {'channels':('сборы','База','Рейд')}, 'tickets': {'channels':('тикеты','очередь'), 'cats':('ТИКЕТЫ',)},
    'progress': {'channels':('профиль','рейтинг')}, 'social': {'channels':('общение',)},
    'voice': {'channels':('Создать',), 'cats':('ПРИВАТЫ',)},
    'moderation': {'channels':('модерация',)}, 'security': {'channels':('сейф-кодов','логи')},
    'welcome': {'channels':('консоль',)}, 'core': {'channels':('терминал',), 'cats':('НЕЙРОСЕТЬ',)},
    'music': {'channels':('Музыка',)}, 'cups': {'channels':('турниры',)},
    'automation': {'channels':('управление',)},
    'guests': {'roles':('Гость',),'cats':('ГОСТЕВАЯ ЗОНА',),'channels':('гостевое-общение','Гостевой вход')},
}


def selection(values, blocked=()):
    selected = set(values)
    if not selected or not selected <= SECTIONS.keys():
        raise ValueError('Выберите хотя бы один доступный раздел.')
    if any(SECTION_MODULE.get(k) in blocked for k in selected):
        raise ValueError('Выбран раздел, недоступный по тарифу.')
    return selected


def available(blocked=()):
    return [k for k in SECTIONS if SECTION_MODULE.get(k) not in blocked]


def structure(layout, selected):
    cats = {c for k in selected for c in SECTIONS[k][1]}
    channels = set().union(*(CHANNELS[k] for k in selected))
    return {c: ' '.join(n for n in names.split()
                        if n in channels)
            for c, names in layout.items() if c in cats}


def disabled_modules(selected):
    # Recruitment shares the existing tickets module internally.
    return {m for k, m in SECTION_MODULE.items()
            if k not in selected and not (m == 'tickets' and selected.intersection({'clan','progress'}))} | {'heal9'}


def migrate_selection(s):
    """Upgrade the old combined events/wipe selection once. Keep current opt-outs."""
    if not s.get("safe_install"):
        return
    sections=set(s.get("installation_sections",()))
    disabled=set(s.get("installation_disabled",()))
    if not s.get("wipe_independent"):
        if "events" in sections and not s.get("disabled8",{}).get("events"):
            sections.add("wipe_center")
            disabled.discard("wipe_center")
        s.update(installation_sections=sorted(sections),wipe_independent=True)
    if "installation_sections" in s:
        # Do not silently turn on a section disabled by a previous version.
        s["installation_disabled"]=sorted(disabled|disabled_modules(sections))


OPERATIONS_KEY = "operations12"
OPERATION_LIMIT = 80


def _operations(s):
    rows = s.setdefault(OPERATIONS_KEY, [])
    if not isinstance(rows, list):
        rows = []
        s[OPERATIONS_KEY] = rows
    return rows


def begin_operation(b, kind, actor, plan=None):
    """Persist a small operation ledger entry before Discord is mutated."""
    now = int(time.time())
    row = {
        "id": secrets.token_urlsafe(9),
        "kind": kind,
        "actor": str(actor),
        "status": "running",
        "step": "preflight",
        "started": now,
        "updated": now,
        "attempts": 1,
    }
    if plan:
        row["target"] = plan.get("target")
        row["selected"] = list(plan.get("selected") or [])
    _operations(b.s).append(row)
    del _operations(b.s)[:-OPERATION_LIMIT]
    b.db.save()
    return row


def update_operation(b, operation_id, *, status=None, step=None, error=None):
    if not operation_id:
        return None
    row = next((item for item in _operations(b.s) if item.get("id") == operation_id), None)
    if not row:
        return None
    if status=="failed":
        row["last_step"]=row.get("step")
    if status:
        row["status"] = status
    if step:
        row["step"] = step
    if error:
        row["error"] = str(error)[:300]
    elif status in ("complete", "interrupted"):
        row.pop("error", None)
    row["updated"] = int(time.time())
    b.db.save()
    return row


def latest_operation(s, *, active=False):
    rows = s.get(OPERATIONS_KEY, ())
    if not isinstance(rows, list):
        return None
    if active:
        rows = [row for row in rows if row.get("status") == "running"]
    return dict(rows[-1]) if rows else None


def operation_history(s, limit=12):
    rows = s.get(OPERATIONS_KEY, ())
    if not isinstance(rows, list):
        return []
    return [dict(row) for row in reversed(rows[-limit:])]


def recover_operations(s):
    """Mark in-flight mutations as interrupted after a process restart."""
    changed = False
    now = int(time.time())
    rows = s.get(OPERATIONS_KEY, ())
    if not isinstance(rows, list):
        return False
    for row in rows:
        if row.get("status") == "running":
            row.update(status="interrupted", last_step=row.get("step"), step="restart", updated=now)
            changed = True
    return changed


def components(items):
    """Compare actual Discord buttons/selects with the view produced by the renderer."""
    return sorted([[item.custom_id, bool(getattr(item,"disabled",False)),
                    sorted(opt.value for opt in getattr(item,"options",()))]
                   for item in items if getattr(item,"custom_id",None)])


def configured(s, get_object, section):
    return all(get_object(group, s.get(group, {}).get(name, 0))
               for group, names in REQUIRED[section].items() for name in names)


def active(s, section):
    return not s.get('safe_install') or section in s.get('installation_sections', ())


def module_enabled(s, key, blocked=()):
    """Effective runtime switch. Ticket transport is shared with clan and progress."""
    return (key not in blocked and key not in s.get("module_pending", ())
            and key not in s.get("installation_disabled", ())
            and not s.get("disabled8", {}).get(key, False))


def section_status(s, key, blocked, get_object):
    module = SECTION_MODULE.get(key, key)
    if module in blocked:
        return "Тариф"
    if module in s.get("module_pending", ()):
        return "Не применён"
    if not active(s,key) or not module_enabled(s,module,blocked):
        return "Отключён"
    if not s.get("ready"):
        return "Не настроен"
    if not configured(s,get_object,key):
        return "Нужны привязки"
    return "Включён"


def panel_enabled(s,key,blocked=()):
    if not panel_active(s,key):
        return False
    name = "рейтинг" if key == "week76" else key
    owners = [section for section,names in CHANNELS.items() if name in names]
    return not owners or any(active(s,k) and module_enabled(s,k,blocked) for k in owners)


def panel_active(s, key):
    if not s.get('safe_install'):
        return True
    key = 'рейтинг' if key == 'week76' else key
    return any(key in CHANNELS[k] for k in s.get('installation_sections', ()) if k in CHANNELS)


COMMAND_GROUPS = {
    'clan': 'apply review reviewitem refuse refuseok accept interview job',
    'events': 'evarchive stats9 create formats alarm vote list attendance weekly mineweek mark exempt squad ready9 position9 limits9',
    'wipe_center': 'wipe_ready wipe_plan',
    'tickets': 'support anon report idea',
    'progress': 'activity me profile log daily top table place shop preview equip leave',
    'voice': 'transfer invite',
    'moderation': 'comms_lock moderation desk lookup warn clear slowmode kickstaff banstaff tempban',
    'security': 'vault9', 'core':'ai aimode aiadmin aiconfig', 'music':'play pause',
    'cups':'newcup cup cups', 'guests':'guests guest guestyes guestvoice',
}
COMMAND_SECTION = {cmd: section for section, commands in COMMAND_GROUPS.items() for cmd in commands.split()}


def external_ids(s, group):
    return set(s.get('installation_external', {}).get(group, ()))


def remember_external(s, group, uid):
    if s.get('safe_install'):
        ids = s.setdefault('installation_external', {}).setdefault(group, [])
        if uid not in ids:
            ids.append(uid)
