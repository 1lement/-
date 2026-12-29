from ..core import window as private_window
"""Role-aware Discord console; all components route by stable custom_id."""

import asyncio, logging, secrets, time, io
import discord as d
from ..core import access as ac
from ..core import health as h
from ..core import dispatch
from ..cogs import guests as guests
from ..core import layout as layout
import bunker_installation as installer

pending = {}
control = asyncio.Lock()
special = set(
    "settings diag diagnostic repair backup help help8 cfg8 choose8 save8 bind8 toggle8 yes8 no8 admin8 setup".split()
)
danger = set(
    "delete kick ban transfer adjust rates wipeconfirm upgrade job approve deny mdrevoke mdapprove mdreject guestblock guestremove aiconfig mdwords mdaccess mdguard".split()
)


def ticket(i, key, x):
    now = time.monotonic()
    for ref, entry in list(pending.items()):
        if entry[0] <= now:
            pending.pop(ref, None)
    if len(pending) > 1000:
        raise ValueError("Слишком много подтверждений. Подождите 30 секунд.")
    ref = secrets.token_hex(10)
    pending[ref] = (
        now + 30,
        i.user.id,
        i.guild.id,
        getattr(i, "channel_id", 0),
        key,
        x,
    )
    return ref


def consume(i, ref):
    p = pending.get(ref)
    if (
        not p
        or time.monotonic() >= p[0]
        or p[1:4] != (i.user.id, i.guild.id, getattr(i, "channel_id", 0))
    ):
        raise ValueError(
            "Подтверждение устарело или предназначено другому участнику. Откройте панель заново."
        )
    pending.pop(ref)
    return p[4:]


async def ask(b, i, key, x, body, *, report=None):
    if hasattr(i, "extras"):
        i.extras["pending"] = True
    ref = ticket(i, key, x)
    await private_window.follow(i,
        ephemeral=True,
        **({"file": report} if report else {}),
        embed=h.embed(
            "Подтверждение · 30 секунд",
            body + "\nПосле отмены изменений не будет.",
            "warn",
        ),
        view=b.buttons("yes8." + ref + "|Да, подтвердить", "no8." + ref + "|Отмена"),
    )


def menu(key, options, placeholder):
    return d.ui.Select(
        custom_id="b7:" + key,
        placeholder=placeholder,
        options=[
            d.SelectOption(label=str(label)[:90], value=str(value))
            for value, label in options
        ][:25],
    )


def instructions(lvl):
    topics = {
        "start": (
            "Начало",
            "/support — обращения и ответы. /status — роль, заявка и отклики. В КПП подайте заявку или примите правила гостя. Для гостевой комнаты используйте вход в гостевой зоне.",
        )
    }
    if lvl >= 1:
        topics.update(
            player=(
                "Игрок",
                "/profile — карточка и награды. В рейтинге доступна явка. До старта меняйте ответ в «сборы». В приват войдите через «Создать».",
            ),
            tools=(
                "Инструменты",
                "/play в «Музыке», /ai для CORE. Калькулятор рейда находится в профиле. Участвуйте в турнирах через «турниры».",
            ),
        )
    if lvl >= 2:
        topics.update(
            staff=(
                "Штаб",
                "Управление → сборы, антирейд, турниры, архив. Выберите участника в /moderation. /clear, /case, /history и /slowmode работают с учётом должности и канала.",
            )
        )
    if lvl == 3:
        topics.update(
            lead=(
                "Лидер",
                "/diag — диагностика. /settings — привязки и модули. /repair — поиск объектов. /backup — обе базы в ЛС. /full_setup и /factory_reset — только владелец сервера. /maintenance — техработы. /black9 и /unblacklist — ЧС. /season9 — период аналитики.",
            )
        )
    return topics


def verify_target(b, g, group, key, uid, *, bindings=None):
    proposed = bindings or {}
    categories = proposed.get("cats", b.s.get("cats",{}))
    if key not in h.index().get(group, []):
        raise ValueError("Выберите раздел заново.")
    cup = b.s.get("cup") or {}
    if uid and (uid in (b.s.get("cup_title_id"),cup.get("temp_role"),*b.s.get("cup_tier_ids",{}).values()) or uid in cup.get("resources",{}).values()):
        raise ValueError("Турнирные роли и каналы нельзя назначать другим разделам.")
    obj = h.get(g, group, uid)
    if not obj:
        raise ValueError("Объект не найден. Обновите список.")
    if group == "roles" and any(n != key and uid in ac.role_ids(proposed or b.s,n) for n in h.index()["roles"]):
        raise ValueError("ID уже используется в другой группе ролей.")
    if any(n != key and v == uid for n, v in proposed.get(group,b.s[group]).items()):
        raise ValueError(
            "Этот объект уже используется для другой привязки. Выберите другой."
        )
    if group == "roles":
        b.check(
            not obj.managed
            and obj != g.default_role
            and g.me.guild_permissions.manage_roles
            and obj < g.me.top_role,
            "Роль недоступна. Выберите обычную роль ниже роли бота и разрешите управление ролями.",
        )
        if key in layout.jobs + ["Рекрут", "Основа", "Гость"]:
            b.check(
                not obj.permissions.value,
                "Для автоматически выдаваемой роли выберите роль без общесерверных разрешений.",
            )
    else:
        b.check(
            obj.type == h.channeltype(group, key),
            "Тип объекта не подходит. Выберите правильный тип канала.",
        )
        p = obj.permissions_for(g.me)
        b.check(p.view_channel, "Разрешите боту просматривать этот канал.")
        if group == "cats":
            b.check(
                p.manage_channels and p.manage_roles,
                "Разрешите управление каналами и ролями в категории.",
            )
        elif obj.type == d.ChannelType.voice:
            b.check(
                p.connect and p.move_members,
                "Разрешите подключение и перемещение участников.",
            )
        else:
            b.check(
                p.send_messages and p.read_message_history and p.attach_files,
                "Разрешите сообщения, историю и вложения в выбранном канале.",
            )
            if key in ("обновления", "управление", "логи", "модерация", "безопасность", "аналитика","очередь"):
                b.check(
                    b.journal.private(obj),
                    "Сначала закройте канал для всех, кроме штаба и бота.",
                )
        if key == "обновления":
            b.check(obj.category_id == categories.get("ШТАБ"), "Выберите закрытый канал в Штабе.")
        if key in (guests.VOICE, guests.CHAT):
            b.check(
                obj.category_id == categories.get(guests.ZONE),
                "Выберите канал именно в гостевой зоне.",
            )
    return obj


async def panel_ids(b, g):
    for name in (
        k
        for k in b.s["channels"]
        if k
        not in (
            "мейн",
            "справочник",
            "сборы",
            "турниры",
            "логи",
            "безопасность",
            "модерация",
        )
    ):
        c = b.chan(g, name)
        if not c or not hasattr(c, "history"):
            continue
        markers = {
            "управление": "alarm",
            "вступить-в-клан": "apply",
            "рейтинг": "top",
            "профиль": "me",
            "терминал": "ai",
            "контракты": "daily",
            "тикеты": "anon",
            "отпуск": "leave",
            "Музыка": "pause",
            guests.CHAT: "guestvoice",
        }
        if name not in markers:
            continue
        try:
            async for msg in c.history(limit=50):
                if msg.author.id != g.me.id:
                    continue
                keys = {
                    str(getattr(ch, "custom_id", "")).split(".")[0]
                    for row in msg.components
                    for ch in row.children
                }
                if "b7:" + markers[name] in keys:
                    b.s["panels"][name] = {"id": msg.id, "sig": ""}
                    if name != "рейтинг":
                        break
                if name == "тикеты" and "b7:support" in keys:
                    b.s["panels"][name] = {"id": msg.id, "sig": ""}
                    break
                if name == "рейтинг" and keys.intersection({"b7:weekly", "b7:stats9"}):
                    b.s["panels"]["week76"] = {"id": msg.id, "sig": ""}
        except d.HTTPException:
            logging.exception("Поиск прежних панелей")


async def repair(b, i, commit=None):
    g = i.guild
    s = b.s
    if s.get('safe_install') or not s.get('ready'):
        return await setup_wizard(b, i, ['existing'], None, False)
    changes, issues = h.candidates(g, s)
    if commit is None:
        text = (
            "\n".join(f"{group} · {key} → {uid}" for group, key, uid in changes)
            + "\nПроверить вручную — "
            + (", ".join(issues) or "нет")
        )
        return await ask(
            b,
            i,
            "bind8",
            [changes, issues, s.get("rev8", 0)],
            f"Привязать сервер {g.name} ({g.id})? Найдено {len(changes)} совпадений, требуют выбора {len(issues)}. Сверьте ID, особенно роль Лидера. Каналы и роли не удаляются. Утраченные балансы не восстановятся.",
            report=d.File(io.BytesIO(text.encode("utf-8-sig")), filename="repair.txt"),
        )
    b.check(
        commit == [changes, issues, s.get("rev8", 0)],
        "Список объектов изменился. Выполните /repair повторно.",
    )
    b.check(not b.busy and not s.get("rebuild"), "Сначала завершите обслуживание.")
    b.busy = True
    try:
        b.install74.backup(b, g)
        s["guild"] = g.id
        for group, name, uid in changes:
            s[group][name] = uid
        s["rev8"] = s.get("rev8", 0) + 1
        if not issues:
            s["ready"] = True
            s["guest73"] = True
            s["version"] = "8.0"
            await panel_ids(b, g)
        b.db.save()
    finally:
        b.busy = False
    return await b.reply(
        i,
        "Сопоставление сохранено. "
        + (
            "Откройте /settings, выберите отсутствующие объекты и повторите /repair."
            if issues
            else "Проверьте /diag и войдите в «Создать». Панели обновятся автоматически."
        ),
    )


def installation_signature(g, s):
    return [s.get('rev8', 0), sorted(r.id for r in g.roles), sorted(c.id for c in g.channels)]


async def setup_wizard(b, i, args, x, confirmed):
    g, s = i.guild, b.s
    b.check((i.user.id == g.owner_id or ac.technician(s,i.user)), 'Мастер установки доступен владельцу и тех. администратору.')
    b.check(s.get('guild', 0) in (0, g.id) and not b.busy and not s.get('rebuild') and not s.get('radio') and not s.get('lock74'), 'Завершите обслуживание или проверьте привязку базы.')
    if s.get('wizard04') or s.get('guild') == g.id:
        import bunker_setup
        root = bunker_setup.url()
        if args in (['fresh'],['install'],['minimal']):
            from aiohttp import web
            try:
                if confirmed:
                    result=await bunker_setup.handle(b,g,i.user.id,dict(op='apply',token=x))
                    return await b.reply(i,result['report'][:1800])
                info=bunker_setup.describe(b,g)
                requested=(info.get('pending') or {}).get('selected',info['selected'])
                selected=[k for k in requested if k in info['available']]
                minimal=args==['minimal']
                plan=await bunker_setup.handle(b,g,i.user.id,dict(op='preview',kind='fresh' if minimal else args[0],selected=['hq'] if minimal else selected,rev=s.get('rev8',0)))
                return await ask(b,i,'setup.'+args[0],plan['token'],
                    'Проверьте план в файле. Пересборка с нуля отвяжет все старые каналы. Переписка сохранится. Перед применением будет создана копия.',
                    report=d.File(io.BytesIO('\n'.join(plan['lines']).encode('utf-8-sig')),filename='setup-plan.txt'))
            except web.HTTPException as exc:
                return await b.reply(i,exc.text)
        return await b.reply(i, f'Мастер установки BUNKER\nВыберите сервер «{d.utils.escape_markdown(g.name)}» • {root}/servers\nНастройте роли, каналы и модули • {root}/panel\nЗдесь можно восстановить или заново создать доступные подключённые модули.',
                             ['setup.install|Восстановить недостающее','setup.fresh|Пересобрать с нуля','setup.minimal|Начать только со Штаба'])
    mode = args[0] if args else 'home'
    allowed = installer.available(ac.blocked)
    if mode == 'home':
        return await b.reply(i, 'Сначала подключите BUNKER без создания структуры. После этого откройте веб-панель и вручную выберите модули, роли и каналы. BUNKER не будет угадывать роли по названию и не создаст роли клана автоматически.', [
            'setup.connect|Первичное подключение', 'setup.existing|Привязать существующие объекты', 'setup.custom|Устаревшая установка с планом', 'settings.clan|Профиль клана', 'diag|Диагностика'])
    if mode == 'connect':
        # Web-first installation deliberately creates only the technical role.
        # All clan roles, channels and categories are selected by the owner later.
        b.check(s.get('guild', 0) in (0, g.id), 'База уже привязана к другому серверу.')
        if not confirmed:
            return await ask(b, i, 'setup.connect', [[], installation_signature(g, s)],
                'Первичное подключение создаст только роль технического администратора. Каналы, категории и роли клана не создаются. После подтверждения откройте веб-панель для ручной настройки.')
        b.check(isinstance(x, list) and len(x) == 2 and x[1] == installation_signature(g, s),
                'Структура сервера изменилась. Откройте /setup заново.')
        async with control:
            b.check(not b.busy, 'Завершите текущее обслуживание.')
            b.busy = True
            try:
                b.install74.backup(b, g)
                role = g.get_role(s['roles'].get(ac.TECH, 0))
                if not role and not any(g.get_role(rid) for rid in ac.role_ids(s,ac.TECH)):
                    role = await dispatch.send(g.create_role, name=layout.title_role(ac.TECH),
                        colour=d.Colour(0x00C8FF), permissions=d.Permissions.none(),
                        reason='BUNKER • техническая роль для веб-панели')
                    s['roles'][ac.TECH] = role.id
                s['guild'] = g.id
                s['safe_install'] = True
                s['web_first'] = True
                s['installation_sections'] = []
                s['installation_mode'] = 'web-first'
                s['ready'] = False
                s['rev8'] = s.get('rev8', 0) + 1
                b.db.save()
            finally:
                b.busy = False
        return await b.reply(i, 'BUNKER подключён в безопасном режиме. Создана только роль технического администратора. Откройте веб-панель владельца и настройте модули, роли и каналы вручную.', ['settings|Открыть настройки', 'diag|Проверить права', 'setup.home|Назад'])
    if mode == 'existing':
        # Binding only: no automatic matching by name, no Discord mutations.
        return await b.reply(i, 'Сопоставьте нужные объекты по ID через меню. Каждая привязка требует подтверждения. Необязательные объекты можно пропустить. После этого нажмите «Активировать». Каналы должны уже иметь необходимые разрешения. Гостевой доступ требует ручной проверки изоляции.', [
            'cfg8.roles.0|Привязать роли', 'cfg8.cats.0|Привязать категории', 'cfg8.channels.0|Привязать каналы', 'setup.activate|Активировать', 'setup.home|Назад'])
    if mode == 'custom':
        if s.get('web_first'):
            return await b.reply(i, 'Для этого сервера включён безопасный режим. Сначала привяжите существующие роли и каналы через веб-панель или раздел «Привязать существующие объекты». Автоматическое создание ролей отключено.', [
                'setup.existing|Привязать существующие объекты', 'settings|Открыть настройки', 'setup.home|Назад'])
        v = b.buttons('setup.existing|Использовать свои каналы', 'setup.home|Назад')
        v.add_item(d.ui.Select(custom_id='b7:setup.select', placeholder='Какие разделы создать?', min_values=1, max_values=len(allowed), options=[d.SelectOption(label=installer.SECTIONS[k][0], value=k, default=k in s.get('installation_sections', ())) for k in allowed]))
        return await private_window.follow(i, ephemeral=True, embed=h.embed('Гибкая установка', 'Выберите один или несколько разделов. Будут созданы только недостающие объекты выбранных разделов. Существующие привязки и переписка сохраняются.'), view=v)
    if mode == 'activate' and not confirmed:
        bound = [k for k in allowed if installer.configured(s, lambda group, uid:h.get(g, group, uid), k)]
        b.check(bound, 'Сначала привяжите каналы, категории и роли хотя бы одного раздела.')
        v = b.buttons('setup.existing|К привязкам')
        v.add_item(d.ui.Select(custom_id='b7:setup.bindselect', placeholder='Какие разделы активировать?', min_values=1, max_values=len(bound), options=[d.SelectOption(label=installer.SECTIONS[k][0],value=k,default=k in s.get('installation_sections', ())) for k in bound]))
        return await private_window.follow(i, ephemeral=True, embed=h.embed('Активация существующих объектов','Доступны разделы, для которых настроены основные привязки. Выберите нужные; ничего не создаётся и не переименовывается.'),view=v)
    b.check(mode in ('full', 'select', 'bindselect'), 'Откройте /setup заново.')
    if confirmed:
        b.check(isinstance(x, list) and len(x) == 2 and x[1] == installation_signature(g, s), 'Структура или привязки изменились. Сформируйте план заново.')
        selected = installer.selection(x[0], ac.blocked)
    elif mode == 'full':
        selected = set(allowed)-{"updates"}
    elif mode in ('select', 'bindselect'):
        selected = installer.selection((getattr(i, 'data', None) or {}).get('values', []), ac.blocked)
    chosen = installer.structure(layout.layout, selected)
    if mode != 'bindselect':
        missing=installer.missing_creation_permissions(g.me.guild_permissions)
        b.check(not missing, 'Не хватает прав: '+', '.join(missing)+'. Проверьте иерархию ролей.')
    else:
        b.check(all(installer.configured(s,lambda group,uid:h.get(g,group,uid),k) for k in selected),'Не все обязательные привязки выбранных разделов доступны.')
    # Validate selected and already bound objects for either installation mode.
    scope_channels={n for names in chosen.values() for n in names.split()}
    scope_cats=set(chosen)
    if 'guests' in selected:
        scope_channels.update((guests.CHAT,guests.VOICE));scope_cats.add(guests.ZONE)
    for group, scope in (('roles',set(h.index()['roles'])),('cats',scope_cats),('channels',scope_channels)):
        for name,uid in s[group].items():
            if name in scope and h.get(g,group,uid):
                verify_target(b,g,group,name,uid)
    if not confirmed:
        lines = ['Разделы: ' + ', '.join(installer.SECTIONS[k][0] for k in allowed if k in selected)]
        if mode == 'bindselect':
            lines += ['Создание объектов: 0', 'Существующие привязки:'] + [f'{group}: {name} → {uid}' for group in ('roles', 'cats', 'channels') for name, uid in s[group].items()]
        else:
            lines += ['Роли клана не создаются. Выберите существующие роли на сайте.']
            for cat, names in chosen.items():
                if not g.get_channel(s['cats'].get(cat, 0)):
                    lines.append('Категория: ' + cat)
                lines.extend('Канал: ' + n for n in names.split() if not layout.channel(g, s, n) and (n!='справочник' or 'COMMUNITY' in g.features))
            if 'КПП' in chosen and 'COMMUNITY' not in g.features:
                lines.append('Форум «справочник» пропущен: Discord Community не включён.')
            if 'guests' in selected:
                b.check(g.get_role(s["roles"].get("Гость",0)), "Сначала привяжите гостевую роль.")
                lines.append('Гостевая зона: создать отсутствующие категорию и каналы. Разрешения старых каналов не меняются.')
        lines.append('Удаление, перемещение и переименование: 0. Новая роль Лидер не получает Discord Administrator.')
        return await ask(b, i, 'setup.' + mode, [sorted(selected), installation_signature(g, s)], 'Подтвердите план установки. Откройте файл для проверки списка объектов. Старые роли, каналы, сообщения и права сохраняются. Резервная копия создаётся перед установкой.', report=d.File(io.BytesIO('\n'.join(lines).encode('utf-8-sig')), filename='setup-plan.txt'))
    async with control:
        b.check(not b.busy and x[1] == installation_signature(g, s), 'Сервер изменился. Откройте /setup снова.')
        b.busy = True
        try:
            b.install74.backup(b, g)
            s['safe_install'] = True
            for group in ('roles', 'cats', 'channels'):
                for uid in s[group].values():
                    installer.remember_external(s, group, uid)
            s['guild'] = g.id
            from bunker_config import clan_settings
            s['clan'] = clan_settings(s, g)
            s['installation_sections'] = sorted(selected)
            s['installation_mode'] = mode
            s['installation_disabled'] = sorted(installer.disabled_modules(selected))
            s['rev8'] = s.get('rev8', 0) + 1
            b.db.save()
            if mode != 'bindselect':
                await layout.setup(g, b.db, selected=selected)
            s['guest73'] = 'guests' in selected and all(h.get(g, group, s[group].get(name, 0)) for group, name in (('roles', guests.ROLE), ('cats', guests.ZONE), ('channels', guests.CHAT), ('channels', guests.VOICE)))
            if 'clan' not in selected:
                import bunker_access
                s['clan']['recruiting']=False
                bunker_access.set_recruitment(g.id,s['clan']['name'],False,s['clan'])
            s['ready'] = True
            b.db.save()
        finally:
            b.busy = False
    return await b.reply(i, 'Установка сохранена. Панели появятся в привязанных каналах автоматически. Откройте /diag для проверки прав. Для добавления разделов используйте /setup; снятие выбора не удаляет старые каналы. Гостевой доступ требует ручной проверки изоляции.', ['settings|Настройки', 'diag|Диагностика', 'setup.home|Мастер установки'])


async def route(b, i, key, args, x, confirmed=False):
    g = i.guild
    s = b.s
    values = (getattr(i, "data", None) or {}).get("values", [])
    if key in ("diag", "diagnostic"):
        return await h.pages(i, "Диагностика БУНКЕР", h.inspect(b, g))
    if key in ("help", "help8"):
        topics = instructions(ac.level(s, i.user))
        title, body = topics.get(values[0] if values else "start", topics["start"])
        v = d.ui.View(timeout=None)
        v.add_item(
            menu("help8", [(k, t) for k, (t, _) in topics.items()], "Раздел справки")
        )
        return await private_window.follow(i, ephemeral=True, embed=h.embed(title, body), view=v)
    if key == "backup":
        return await b.reply(i, await h.backup(b, g, i.user))
    if key == "admin8":
        return await b.reply(
            i,
            "Настройки Лидера",
            [
                *(["vault9.menu|Управление кодами"] if ac.privileged(s,i.user) else []),
                "settings|Привязки",
                "extroles|Роли штаба",
                "handbook|Темы справочника",
                "diag|Диагностика",
                "repair|Восстановление",
                "backup|Копия в ЛС",
                "upgrade|Обновить бота",
                *(
                    ["setup.install|Восстановить недостающее", "setup.fresh|Пересобрать с нуля"]
                    if (i.user.id == g.owner_id or ac.technician(s,i.user))
                    else []
                ),
                "maintenance|Техработы",
                "season9|Новый вайп",
                "black9|Чёрный список",
                "undo9|Откат тарифа",
                "adjust|Изменить BP",
                "rates|Тарифы",
                "security|Безопасность",
                "aiadmin|Настройки CORE",
                "logmode|Режим логов",
                "snapshot|Локальная копия",
                "journal|Настройки журнала",
            ],
        )
    if key in ("repair", "bind8"):
        async with control:
            return await repair(b, i, x if confirmed else None)
    if key == "setup":
        return await setup_wizard(b, i, ['full'] if args == ['build'] else args, x, confirmed)
    if key == "settings":
        import bunker_web, portal
        items = [
                *(
                    ["support.tech|Тех. администратор"]
                    if (i.user.id == g.owner_id or ac.technician(s,i.user))
                    else []
                ),
                "support.config|Поддержка",
                "settings.home|Мастер установки",
                "settings.clan|Профиль клана",
                "settings.steam|Steam",
                "cfg8.roles.0|Роли",
                "cfg8.channels.0|Каналы",
                "cfg8.cats.0|Категории",
                "cfg8.modules.0|Модули",
                "diag|Диагностика",
                "repair|Сопоставить",
            ]
        if (i.user.id == g.owner_id or ac.technician(s,i.user)) and portal.runner:
            view = b.buttons(*items)
            panel_url = bunker_web.issue(g, portal.domain_name(), i.user.id)
            view.add_item(d.ui.Button(label="Веб-панель", url=panel_url))
            view.add_item(d.ui.Button(label="Клан в топе", url=panel_url.replace("/panel#", "/panel?section=clanprofile#")))
            return await private_window.follow(
                i, ephemeral=True, view=view,
                embed=h.embed("Настройки", "Личная ссылка на веб-панель действует 5 минут. Не пересылайте её. После изменения настроек проверьте /diag."))
        return await b.reply(i, "Выберите раздел. После изменения роли или канала проверьте /diag. Для переноса прав на Discord используйте синхронизацию структуры.", items)
    group = args[0]
    page = int(args[1])
    keys = list(ac.modules) if group == "modules" else h.index()[group]
    rev = s.get("rev8", 0)
    if key == "cfg8":
        sub = keys[page * 20 : page * 20 + 20]
        v = b.buttons(
            *b.events76.pages("cfg8." + group, page, (len(keys) + 19) // 20),
            "settings|К настройкам",
        )
        v.add_item(
            menu(
                f"choose8.{group}.{page}.{rev}",
                [(keys.index(k), ac.modules.get(k, k)) for k in sub],
                "Выберите настройку",
            )
        )
        lines = []
        for k in sub:
            if group == "modules":
                lines.append(
                    ac.modules[k] + (" · ✅" if ac.enabled(s, k) else " · выключен")
                )
            else:
                uid = s[group].get(k, 0)
                obj = h.get(g, group, uid)
                lines.append(
                    f"{k} → {obj.mention if obj else '❌ не найден'} · {uid or '—'}"
                )
        return await private_window.follow(i,
            ephemeral=True,
            embed=h.embed("Настройки", "\n".join(lines)),
            view=v,
            allowed_mentions=d.AllowedMentions.none(),
        )
    b.check(int(args[2]) == rev, "Настройки изменились. Откройте /settings заново.")
    idx = int(values[0] if key == "choose8" else args[3])
    name = keys[idx]
    if group == "roles" and name in (ac.TECH, "Лидер") and i.user.id != g.owner_id and not ac.technician(s,i.user):
        raise ValueError(
            "Привязку меняет владелец или тех. администратор."
        )
    if group == "modules":
        if name in s.get('installation_disabled', ()):
            raise ValueError('Этот модуль не установлен. Выберите раздел в /setup. Автовосстановление старых объектов отключено в защищённом режиме.')
        if not confirmed:
            return await ask(
                b,
                i,
                f"toggle8.modules.{page}.{rev}.{idx}",
                [],
                ("Отключить" if ac.enabled(s, name) else "Включить")
                + " модуль «"
                + ac.modules[name]
                + "»? Текущие таймеры продолжат работу.",
            )
        if hasattr(i, "extras"):
            i.extras["delta"] = ac.modules[name] + (
                " · включён → отключён"
                if ac.enabled(s, name)
                else " · отключён → включён"
            )
        b.check(not s.get("wizard04"),"Используйте мастер в веб-панели.")
        b.check(name not in s.get("module_pending",()),
                "Сначала проверьте установку модуля в веб-панели.")
        b.check(not (name=="cups" and ac.enabled(s, name) and
                     (s.get("cup") or {}).get("phase") in ("open","preparing","live")),
                "Перед отключением завершите турнир или подтвердите его отмену в разделе «Турниры».")
        s.setdefault("disabled8", {})[name] = ac.enabled(s, name)
    elif key == "choose8":
        v = d.ui.View(timeout=None)
        cid = f"b7:save8.{group}.{page}.{rev}.{idx}"
        sel = (
            d.ui.RoleSelect(custom_id=cid)
            if group == "roles"
            else d.ui.ChannelSelect(
                custom_id=cid, channel_types=[h.channeltype(group, name)]
            )
        )
        v.add_item(sel)
        return await private_window.follow(i,
            ephemeral=True,
            embed=h.embed(
                name, "Выберите новый объект. Действие потребует подтверждения."
            ),
            view=v,
        )
    else:
        uid = int(x[0] if confirmed else values[0])
        obj = verify_target(b, g, group, name, uid)
        if not confirmed:
            return await ask(
                b,
                i,
                "save8." + ".".join(args),
                [uid],
                f"Изменить {name} на {obj.mention} ({uid})? Проверьте права и назначение.",
            )
        if hasattr(i, "extras"):
            i.extras["delta"] = f"{name} · {s[group].get(name, 0)} → {obj.name} ({uid})"
        if group == "roles" and uid not in s.setdefault("preserved", []):
            s["preserved"].append(uid)
        installer.remember_external(s, group, uid)
        if group == "roles":
            s.setdefault("role_links",{})[name] = [v for v in s.get("role_links",{}).get(name,[]) if v != uid]
        s[group][name] = uid
        if group == "channels":
            s["panels"].pop(name, None)
            if name == "рейтинг":
                s["panels"].pop("week76", None)
    s["rev8"] = rev + 1
    b.db.save()
    if group == "roles":
        ac.refresh(b,g)
    s.pop("support_applied", None)
    return await b.reply(
        i, "Настройка сохранена. Проверьте /diag.", ["settings|Настройки"]
    )


def register(b):
    def make(name, text):
        async def handler(i: d.Interaction):
            await b.handle(i, name)

        b.tree.command(name=name, description=text)(handler)

    @b.tree.command(
        name="factory_reset",
        description="Предпросмотр сброса управляемой структуры • Лидер",
    )
    async def factory(i: d.Interaction):
        await b.handle(i, "wipe")

    for k, t in {
        "full_setup": "Создать недостающую инфраструктуру • Лидер",
        "maintenance": "Техническое обслуживание",
        "comms_lock": "Включить радиодисциплину на срок из настроек сервера или снять мут",
        "activity": "Активность клана",
        "season9": "Сохранить срез сезона и начать новый",
        "black9": "Добавить в чёрный список",
        "diag": "Проверка прав, каналов, ролей и баз",
        "diagnostic": "Диагностика сервера",
        "backup": "Проверенная копия баз в ЛС",
        "settings": "Панель Лидера",
        "help": "Справка по вашим правам",
        "repair": "Предпросмотр восстановления привязки",
    }.items():
        make(k, t)
