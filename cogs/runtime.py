from . import plus
from . import player_menu
from . import vault
from ..core import window as private_window
import render_budget
import bunker_access as licenses
from bunker_config import clan_settings
import textwrap
from . import support
from ..core import mail
from . import onboarding as wizard
from ..cogs import community
from ..cogs import operations as bunker
from ..core import dispatch as dispatch
from ..cogs import steam_login as steam_login
from ..core import access as access8
from ..core import health as health8
from ..cogs import settings as console8
from ..core import errors as answers76
from ..cogs import events as events76
from .. import install as install74
from ..cogs import live as live74
from ..cogs import assistant as core74
from ..cogs import mod as mod74
from ..cogs import guests as guests
from ..core.journal import Journal, person as person_label
from ..cogs import tournament as arena
from . import cup_control
from ..cogs import music as music
from ..core import themes as themes
from ..cogs import raid as raid
import os, logging, getpass, asyncio, time, hashlib, io, sys
from pathlib import Path
from datetime import datetime
import discord as d
from discord.ext import tasks
from ..core.layout import *
from ..core.engine import *
from ..cogs import art as art

restarting = False
B = sys.modules[__name__]


PANEL_ACTIONS = {
    "управление": [
            "alarm|Антирейд дома",
            "review|Очередь заявок",
            "support.queue|Обращения",
            "support.stats.7|Поддержка • статистика",
            "guides|Памятка",
            "formats|Создать сбор",
            "comms_lock|Радиодисциплина",
            "activity|Активность",
            "newcup|Создать турнир",
            "cups|Архив турниров",
            "evarchive|Архив сборов",
            "admin8|Панель Лидера",
            "exempt|Освободить",
            "mark|Подтвердить явку",
            "guests|Гости",
            "desk|Участники и модерация",
            "lookup|Найти по ID",
            "refresh|Обновить панели",
            "journal.export|Журнал действий • TXT",
        ],
    "терминал": ["ai|Открыть мой чат"],
    "профиль": [
            "me|Мой профиль",
            "log|История",
            "daily|Контракты",
            "table.bp.0|Рейтинг",
            "shop|Оформление",
            "calc|Калькулятор рейда",
            "archive|Архив",
        ],
    "контракты": ["daily|Мой прогресс", "log|Награды"],
    "очередь": [
            "support.queue|Открытые",
            "support.archive|Архив",
            "support.stats.7|Статистика",
        ],
    "Музыка": ["pause|Пауза / Продолжить", "silence|Остановить"],
    "отпуск": ["leave|Запросить отпуск", "back|Я вернулся"],
}


HQ_GROUPS = {
    "clan": ("Управление кланом", {"review", "admin8", "desk", "lookup", "guests", "exempt"}),
    "events": ("Активность и дисциплина", {"activity", "comms_lock", "mark", "formats", "evarchive", "newcup", "cups"}),
    "help": ("Поддержка и управление", {"support.queue", "support.stats.7", "guides", "refresh", "journal.export"}),
}


def hq_available(item):
    command = item.split("|", 1)[0].split(".", 1)[0]
    section = policy04.COMMAND_SECTION.get(command)
    return (not section or running04(section)) and community.enabled(B, command)


def hq_view(items, headings=None):
    pairs = [item.split("|", 1) for item in items]
    direct = [item for item in items if item.startswith("alarm|")]
    if any(key == "comms_lock" for key, _ in pairs):
        direct.extend(["comms_lock.mute|Замутить всех", "comms_lock.unmute|Снять мут"])
    view = buttons(*direct)
    for row, (group, (title, keys)) in enumerate(HQ_GROUPS.items(), 1):
        opts = [d.SelectOption(label=label[:100], value=key)
                for key, label in pairs if key in keys]
        if opts:
            view.add_item(d.ui.Select(custom_id="b7:hq05."+group, row=row,
                                      placeholder=(headings or {}).get(group, title), options=opts))
    return view


def buttons(*pairs):
    v = d.ui.View(timeout=None)
    for item in pairs:
        k, label = item.split("|", 1)
        if k == "support.create":
            support.options(
                v,
                "create",
                "Выберите тип обращения",
                list(support.types.items()),
                row=0,
            )
            continue
        v.add_item(
            d.ui.Button(
                label=label,
                custom_id="b7:" + k,
                disabled=k=="apply" and bool(s.get('guild')) and not licenses.recruitment_open(s['guild']),
                style=(
                    d.ButtonStyle.danger
                    if k.startswith(
                        ("wipe", "alarm", "stop", "ban", "deny", "cancel", "delete")
                    )
                    else (
                        d.ButtonStyle.primary
                        if not v.children
                        else d.ButtonStyle.secondary
                    )
                ),
            )
        )
    return v


def check(ok, msg="Нет доступа или действие устарело"):
    if not ok:
        raise ValueError(msg)


def init(directory="data", client=None, command_tree=None):
    global db, s, bot, tree, draw, lock, journal
    global started_at, task_errors, last_sync
    started_at = time.monotonic()
    task_errors = {}
    last_sync = None
    global folder
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    db = Store(folder / "bunker7.db")
    s = db.s
    access8.bind(s)

    intents = d.Intents.default()
    intents.moderation = True
    intents.members = True
    intents.message_content = True
    bot = client or d.Client(
        intents=intents,
        allowed_mentions=d.AllowedMentions.none(),
        activity=d.Game("Клановый бот для RUST"),
    )
    journal = db.journal = Journal(bot, db, buttons, folder / "journal.db")
    health8.init(journal.sql)
    tree = command_tree or d.app_commands.CommandTree(bot)
    draw = asyncio.Semaphore(2)
    lock = asyncio.Lock()


def roster(g):
    db.online = {str(m.id) for m in g.members if has(s, m, base)}


def nick(g, u):
    m = g.get_member(int(u))
    return m.display_name if m else str(u)


def chan(g, k):
    return channel(g, s, k)


def voiceok(m):
    v = m.voice
    return bool(
        v and not (v.mute or v.deaf or v.self_mute or v.self_deaf or v.suppress)
    )


def clock(sec):
    return f"{int(sec) // 3600:02}:{int(sec) % 3600 // 60:02}"


def levelcard(g, q):
    n = q["n"]
    return (
        n % 10,
        "УРОВЕНЬ ПОВЫШЕН",
        [
            nick(g, q["u"]),
            f"Уровень {n - 1}   →   {n}",
            title(n),
            f"Приз   +{q['prize']} скрапа",
            f"Топ вайпа BP   #{q['rank']}",
            f"Топ опыта XP   #{q['xp']}",
        ],
        n,
    )


def board(g, k="bp", page=0):
    a = db.top(k)
    rows = []
    for j, u in enumerate(a[page * 10 : page * 10 + 10], page * 10 + 1):
        p = db.user(u)
        v = (
            clock(p[k])
            if k == "sec"
            else f"LVL {lvl(p[k])}  ·  {p[k]} XP"
            if k == "xp"
            else p[k]
        )
        rows.append(
            f"{j:02}    {nick(g, u)[:19]}    /    {v}"
            + (f"    LV {lvl(p['xp'])}" if k == "bp" else "")
        )
    return (
        4,
        {
            "bp": "ТОП  /  BP",
            "xp": "ТОП  /  XP",
            "raids": "РЕЙДЫ",
            "sec": "ГОЛОС",
            "contracts": "КОНТРАКТЫ",
        }[k],
        [f"Вайп {s['season']}   •   {len(a)} игроков"]
        + (rows or ["Пока нет участников"]),
    )


def boardbuttons(k="bp", page=0):
    return (
        [
            "top.bp.0|Очки",
            "top.xp.0|Уровни",
            "top.sec.0|Голос",
            "top.raids.0|Рейды",
            "top.contracts.0|Контракты",
            "place|Моё место",
        ]
        + ([f"table.{k}.{page - 1}|Назад"] if page else [])
        + ([f"table.{k}.{page + 1}|Далее"] if len(db.online) > (page + 1) * 10 else [])
    )


import bunker_installation as policy04

def running04(key):
    return policy04.active(s,key) and access8.enabled(s,key)

def panels(g):
    yield from bunker.panels(B, g)
    yield (
        "управление",
        (
            4,
            "КОМАНДНЫЙ ЦЕНТР",
            [
                f"В составе  {len(db.online)}   /   БУНКЕР",
                "Активных наказаний  "
                + str(sum(z["active"] for z in s.get("discipline", {}).values())),
                f"Открытых сборов  {sum(not x['closed'] for x in s['events'].values())}",
                f"Приватных комнат  {len(s['rooms'])}",
                f"Активных обращений  {sum(not x['closed'] for x in s['cases'].values()) + sum(z['state'] < 5 for z in support.tickets(B).values())}",
            ],
        ),
        PANEL_ACTIONS["управление"],
    )
    yield (
        "терминал",
        (
            6,
            "CORE  /  ИИ",
            [
                "Персональный чат • /ai",
                "10 минут тишины → предупреждение",
                "Закрытие через час после предупреждения",
            ],
        ),
        PANEL_ACTIONS["терминал"],
    )
    yield "рейтинг", board(g), boardbuttons()
    yield (
        "профиль",
        (
            3,
            "ЛИЧНОЕ ДЕЛО",
            ["Очки вайпа и постоянный уровень", "Активность  /  Участие  /  Скрап"],
        ),
        PANEL_ACTIONS["профиль"],
    )
    yield (
        "контракты",
        (
            7,
            "КОНТРАКТЫ",
            [day(time.time()) + "   /   до 00:00 МСК"]
            + [f"{j[2]}   +{j[3]} BP  ·  {j[4]} скр." for j in db.jobs(time.time())]
            + ["Все три   +50 скрапа", "Автоматическое начисление"],
        ),
        PANEL_ACTIONS["контракты"],
    )
    clan=clan_settings(s,g)
    opened=clan['recruiting']
    note=clan['text'] if opened else clan['closed_text']
    rows=["НАБОР ОТКРЫТ" if opened else "НАБОР ЗАКРЫТ",clan['tag']+" • "+clan['name']]
    if opened:
        rows += [f"{clan['age']}+   /   {clan['hours']} часов",*textwrap.wrap(clan['note'],45)]
    rows += [*textwrap.wrap(note,45),f"В составе  {len(db.online)}"]
    yield ("вступить-в-клан",(0,clan['title'] if opened else clan['closed_title'],rows),
        ["apply|"+clan['apply_label'] if opened else "apply|Набор закрыт", "mystatus|Моя заявка"]
        + (["guest|Войти как гость"] if s.get("guest73") else []))
    if s.get("guest73"):
        role = g.get_role(s["roles"].get("Гость",0))
        yield (
            guests.CHAT,
            (
                6,
                "ГОСТЕВАЯ ЗОНА",
                [
                    f"Гостей   {len(role.members) if role else 0}",
                    f"Комнат   {sum(bool(r.get('guest')) for r in s['rooms'].values())}",
                    "Подключитесь к «Создать» для привата",
                ],
            ),
            [
                "guestvoice|Создать приват",
                "apply|Вступить в клан",
                "guestinfo|Правила",
                "mystatus|Моя заявка",
            ],
        )
    yield (
        "устав",
        (
            9,
            "УСТАВ",
            [
                "Уважайте участников и личные границы",
                "Без читов, спама и разглашения кодов",
                "Следуйте командам штаба на сборах",
                "Сообщайте об отсутствии заранее",
                "Штаб видит события сервера и голосовых комнат",
                "Правки и удаления в общении и медиа — в логах",
            ],
        ),
        [],
    )
    yield support.panel(B, g)
    yield (
        "очередь",
        (4, "СЛУЖБА ПОДДЕРЖКИ", ["Закрытая очередь", "Выберите раздел ниже"]),
        PANEL_ACTIONS["очередь"],
    )
    yield (
        "Музыка",
        (
            6,
            "БУНКЕР FM",
            [
                "/play   •   Название, ссылка или файл",
                "YouTube  /  SoundCloud  /  VK  /  Яндекс",
            ],
        ),
        PANEL_ACTIONS["Музыка"],
    )
    yield (
        "отпуск",
        (
            8,
            "ОТПУСК",
            [
                f"Отдыхают  {sum(p['leave'] > time.time() for p in s['users'].values())}",
                "На время отпуска BP за голос на паузе",
            ],
        ),
        PANEL_ACTIONS["отпуск"],
    )


def eventcard(key, e):
    anti = e["type"] == "Антирейд"
    if anti and not e["closed"]:
        a = list(e["votes"].values())
        rows = [
            f"#{key}  /  ТРЕВОГА НА МЕЙН",
            datetime.fromtimestamp(e["start"], MSK).strftime("%d.%m %H:%M") + " – " + datetime.fromtimestamp(e["end"], MSK).strftime("%H:%M МСК"),
            e.get("reason") or "Защита мейн-базы",
            f"Иду  {a.count(0)}   ·   Я на базе  {a.count(1)}   ·   Не могу  {a.count(2)}",
        ]
        return (2, "АТАКА НА МЕЙН", rows), [
            f"vote.{key}.0|Иду",
            f"vote.{key}.1|Я на базе",
            f"vote.{key}.2|Не могу",
            f"stop.{key}|Снять тревогу",
            f"extend.{key}|Продлить на 15 мин",
        ]
    a = list(e["votes"].values())
    r = e["rate"]
    label = (
        "Отменён"
        if e["cancel"]
        else (
            "Завершён"
            if e["closed"]
            else "Обязательный"
            if e["must"]
            else "Добровольный"
        )
    )
    rows = [
        f"#{key}  /  {label}",
        datetime.fromtimestamp(e["start"], MSK).strftime("%d.%m   %H:%M")
        + " – "
        + datetime.fromtimestamp(e["end"], MSK).strftime("%H:%M МСК")
        + "  •  "
        + e.get("room", "Рейд"),
        *(
            [e["reason"][:32], e["reason"][32:]]
            if len(e.get("reason", "")) > 32
            else [e["reason"]]
            if e.get("reason")
            else []
        ),
        *(["Только Discord · без входа в Rust"] if e.get("room") == "База" else []),
        ("Захожу" if anti else "Будут")
        + f"  {a.count(0)}     "
        + ("На базе" if anti else "Опоздают")
        + f"  {a.count(1)}",
        f"Отказ  {a.count(2)}   /   Резерв  {a.count(3)}   /   Мест  {e['size']}",
        f"Явка  +{r[3]} BP    •    Ответ  +{r[0]}" + ("" if anti else f" / +{r[1]}"),
        (
            f"Отказ −{r[2]}  •  Нет ответа −{r[4]}  •  Неявка −{r[5]}"
            if e["must"] and not e["gap"]
            else "Без штрафов"
        ),
    ]
    if e["closed"]:
        rows.append(f"Итого   {sum(e['result'].values()):+} BP")
    if anti and e["closed"]:
        end = e.get("finished", e["end"])
        return (
            8 if e["cancel"] else 1,
            "ТРЕВОГА ОТМЕНЕНА" if e["cancel"] else "ТРЕВОГА СНЯТА",
            [
                e.get("outcome", "Завершено"),
                "Закрыл  " + e.get("closer", "Автоматически"),
                "Окончание  "
                + datetime.fromtimestamp(end, MSK).strftime("%d.%m %H:%M МСК"),
                "Длительность  " + clock(end - e["start"]),
                f"Откликнулись  {a.count(0) + a.count(1)}",
            ],
        ), [f"list.{key}|Итоги и состав"]
    b = [f"list.{key}|Состав"]
    if not e["closed"] and (anti or time.time() < e["start"]):
        b = (
            [
                f"vote.{key}.0|" + ("Захожу" if anti else "Принять"),
                f"vote.{key}.1|" + ("На базе" if anti else "Опоздаю"),
                f"vote.{key}.2|Отказаться",
            ]
            + b
            + [
                f"stop.{key}|" + ("Снять тревогу" if anti else "Завершить"),
                f"cancel.{key}|Отменить",
            ]
        )
    if not e["closed"] and not anti and time.time() >= e["start"]:
        b.extend([f"stop.{key}|Завершить", f"cancel.{key}|Отменить"])
    if not e["closed"]:
        if e["type"] in ("Рейд", "Антирейд", "Старт вайпа"):
            b.extend(
                [
                    f"squad.{key}|Боевая роль",
                    f"ready9.{key}|Я готов",
                    f"limits9.{key}|Лимиты",
                ]
            )
            rows.append(bunker.positions(e) + f" · готовы {len(e.get('ready9', {}))}")
        b.append(f"attendance.{key}|Моя явка")
    if anti:
        b.extend([f"recall.{key}|Повторный вызов", f"extend.{key}|Продлить на 15 мин"])
    return (2 if anti else 1, "АТАКА НА МЕЙН" if anti else e["type"].upper(), rows), b


async def file(card, **style):
    async with draw:
        data = await render_budget.render(art.render, *card, **style)
    return d.File(io.BytesIO(data), filename="bunker.gif")


async def reply(i, text="", b=None, card=None):
    kw = dict(ephemeral=True)
    if b:
        allowed_items = [
            item
            for item in b
            if not getattr(i, "guild", None)
            or not hasattr(i, "user")
            or access8.visible(s,i,item)
        ]
        if allowed_items:
            kw["view"] = buttons(*allowed_items)
    if card:
        try:
            kw["file"] = await file(card)
        except Exception:
            logging.exception("Личная GIF")
            text = text + "\n" + "\n".join([str(card[1]), *map(str, card[2])])
    if text and isinstance(i, d.Interaction):
        i.extras["outcome"] = text
    if text and isinstance(i, d.Interaction):
        kind = (
            "warn"
            if any(
                w in text.lower()
                for w in (
                    "проверьте",
                    "ошиб",
                    "недоступ",
                    "не удалось",
                    "нет доступа",
                    "только ",
                    "нужн",
                )
            )
            else "ok"
            if any(
                w in text.lower()
                for w in (
                    "сохран",
                    "примен",
                    "принят",
                    "получено",
                    "обновл",
                    "завершён",
                )
            )
            else "info"
        )
        kw["embed"] = health8.embed("БУНКЕР", text, kind)
        await private_window.follow(i, **kw)
        for pos in range(2000, len(text), 2000):
            await private_window.follow(i,
                ephemeral=True,
                embed=health8.embed("Продолжение", text[pos : pos + 2000], kind),
            )
    else:
        await private_window.follow(i, text[:1950] or None, **kw)


# Each guild has a separate runtime module. Only reconcile permanent boards.
_scanned = {}
_panel_keys = {
    "управление", "вступить-в-клан", "терминал", "профиль", "контракты",
    "рейтинг", "week76", "сейф-кодов", "устав", guests.CHAT, "тикеты",
    "очередь", "Музыка", "отпуск",
}
_inactive_text = "BUNKER • Раздел отключён: "


def panel_enabled(key):
    return policy04.panel_enabled(s,key,access8.blocked)


async def deactivate_panel(g,key):
    """Edit only a recognised BUNKER board, never somebody else's message."""
    p=s['panels'].get(key,{})
    c=chan(g,'рейтинг' if key=='week76' else key)
    if not c or not p.get('id') or p.get('sig')=='inactive':return
    if time.time()<p.get('inactive_retry',0):return
    try:
        msg=await c.fetch_message(p['id'])
        if not _board_kind(msg,c,key):
            p['inactive_retry']=int(time.time())+300
            db.save()
            return
        await msg.edit(content=_inactive_text+key,view=None,allowed_mentions=d.AllowedMentions.none())
        p['sig']='inactive'
        p.pop('inactive_retry',None)
        db.save()
    except d.NotFound:
        s['panels'].pop(key,None);db.save()
    except d.HTTPException:
        p['inactive_retry']=int(time.time())+120
        db.save()


def _board_kind(msg, c, key):
    if msg.author.id != c.guild.me.id or getattr(msg, "webhook_id", None):
        return None
    if msg.content==_inactive_text+key and not msg.components:
        return 2
    ids = {str(getattr(x, "custom_id", "") or "").partition(":")[2]
           for row in msg.components for x in getattr(row, "children", ())
           if str(getattr(x, "custom_id", "")).startswith("b7:")}
    roots = {v.split(".")[0] for v in ids}
    if key == "управление" and "hq05" in roots:
        return 2
    if key == "устав":
        # Old charter has no buttons. Match only in the dedicated charter channel.
        if not msg.components and (msg.content.startswith("УСТАВ\n") or
            (not msg.content and not msg.embeds and len(msg.attachments) == 1
             and msg.attachments[0].filename == "bunker.gif")):
            return 2
        return None
    if key == "week76":
        if {"stats9.7","stats9.30","stats9.0"} <= ids:
            return 2
        return 1 if {"weekly","mineweek"} <= roots else None
    if key == "тикеты":
        return 2 if "support.mine" in ids or "anon" in ids else None
    if key == "очередь":
        return 2 if {"support.queue","support.archive"} <= ids and "alarm" not in roots else None
    if key == "контракты" and "me" in roots:
        return None
    if key == "вступить-в-клан" and "guestvoice" in roots:
        return None
    markers = {
        "управление":{"refresh"}, "вступить-в-клан":{"apply","mystatus"},
        "терминал":{"ai"}, "профиль":{"me","log"}, "контракты":{"daily","log"},
        "рейтинг":{"top","place"}, "сейф-кодов":{"vault9"}, guests.CHAT:{"guestvoice"},
        "Музыка":{"pause","silence"}, "отпуск":{"leave","back"},
    }
    return 2 if markers[key] <= roots else None


async def _find_boards(c, key, saved):
    if hasattr(c, "permissions_for"):
        perms = c.permissions_for(c.guild.me)
        if not perms.view_channel or not perms.read_message_history:
            raise PermissionError(f"{c.name} • разрешите БУНКЕРУ видеть канал и читать историю сообщений")
    matches = []
    # Prefer the stored message, even on a busy channel with years of history.
    if saved and hasattr(c,'fetch_message'):
        try:
            msg=await c.fetch_message(saved)
            rank=_board_kind(msg,c,key)
            if rank:
                matches.append((rank,msg))
        except d.NotFound:
            pass
    async for msg in c.history(limit=100):
        if any(m.id==msg.id for _,m in matches):
            continue
        rank = _board_kind(msg, c, key)
        if rank:
            matches.append((rank, msg))
    matches.sort(key=lambda pair: (pair[0], pair[1].id == saved,
                                   pair[1].pinned, pair[1].id), reverse=True)
    return [msg for _, msg in matches]


async def publish(c, key, card, b, content="", e=None, *, ping=None):
    if not c:
        return
    if e is None and key in _panel_keys and not panel_enabled(key):
        return
    async with lock:
        if e and (e["closed"] or card != eventcard(key[5:], e)[0]):
            return
        p = s["panels"].get(key, {})
        boards = None
        permanent = e is None and key in _panel_keys and hasattr(c, "history")
        if permanent and (_scanned.get(key) != (c.id, p.get("id")) or not p.get("sig")):
            boards = await _find_boards(c, key, p.get("id"))
            p = {"id": boards[0].id, "pin_checked": True} if boards else {}
        design=plus.config(s)
        if key=="управление":
            b = [item for item in b if hq_available(item)]
            card=(card[0],design["title"]+" • ШТАБ",*card[2:])
        if key=="устав" and design["rules"]:
            content=d.utils.escape_mentions(design["rules"])
        style={};render_style={'winter':s.get('discord_winter',True) is not False};use_gif=design['gif']
        if permanent and s.get('panel_studio',{}).get(key):
            import bunker_panel_studio
            style=bunker_panel_studio.effective(s,key,licenses.plan(c.guild.id)['name']=='Pro')
            if style:
                # Preserve the semantic animation when changing a heading.
                render_style=dict(accent_override=style.get('color') or None,media_data=style.get('media') or None,kind_override=art.motion.kind_for(card[0],card[1],card[2]),winter=s.get('discord_winter',True) is not False)
                card,b=bunker_panel_studio.apply_style(card,b,style)
                if style.get('motion') in ('gif','text'):use_gif=style['motion']=='gif'
        sig = hashlib.sha256(repr((art.DESIGN_VERSION,card, b, content, c.id,use_gif,style,render_style,
            "hq-radio-v2" if key=="управление" else None,
            licenses.recruitment_open(c.guild.id) if any(x.startswith('apply|') for x in b) else None)).encode()).hexdigest()
        if (
            not e
            and b
            and (key in s["channels"] or key == "week76")
            and p.get("id")
            and not p.get("pin_checked")
            and hasattr(c, "fetch_message")
        ):
            try:
                existing = await c.fetch_message(p["id"])
                if existing.author == c.guild.me:
                    await community.pin(B, c, existing)
                p["pin_checked"] = True
            except d.NotFound:
                p.clear()
            except d.Forbidden:
                logging.warning("Не удалось проверить закрепление %s", key)
        if p.get("sig") == sig or (
            p.get("sig") == "fallback:" + sig and time.time() < p.get("retry76", 0)
        ) or (
            p.get('failed_sig')==sig and time.time()<p.get('retry76',0)
        ):
            return
        try:
            if not use_gif:
                f=None
                content=(content+"\n**"+str(card[1])+"**\n"+"\n".join(map(str,card[2])))[:1950]
            else:
                f = await file(card,**render_style)
        except Exception:
            logging.exception("Панель без GIF")
            # Keep the last working attachment on transient rendering failures.
            if p.get('id') and p.get('sig') and not p['sig'].startswith('fallback:') and not any(x.startswith('apply|') for x in b):
                p['retry76']=int(time.time())+120
                p['failed_sig']=sig
                s['panels'][key]=p
                db.save()
                return
            f = None
            content = (content + "\n" + "\n".join([str(card[1]), *map(str, card[2])]))[
                :1950
            ]
            sig = "fallback:" + sig
        if e and e["closed"]:
            return
        v = hq_view(b, style.get("headings")) if key == "управление" else buttons(*b)
        mid = p.get("id") or (e and e.get("mid"))
        if mid:
            try:
                await c.get_partial_message(mid).edit(
                    content=content or None, attachments=[f] if f else [], view=v,
                    allowed_mentions=d.AllowedMentions.none()
                )
            except d.NotFound:
                mid = None
                if f:
                    f.reset()
        if not mid:
            if e and e["closed"]:
                return
            msg = await c.send(
                content or None,
                **({"file": f} if f else {}),
                view=v,
                allowed_mentions=(
                    d.AllowedMentions(
                        everyone=False,
                        roles=False,
                        replied_user=False,
                        users=[d.Object(id=int(ping))],
                    )
                    if ping is not None
                    else (
                        d.AllowedMentions(roles=True)
                        if e and not e.get("posted")
                        else d.AllowedMentions.none()
                    )
                ),
            )
            mid = msg.id
            if not permanent and not e and b and (key in s["channels"] or key == "week76"):
                await community.pin(B, c, msg)
        if e != None:
            e["mid"] = mid
            e["channel"] = c.id
            if e["closed"]:
                e["purge"] = True
            if not e.get("posted"):
                e["posted"] = int(time.time())
                if e["start"] - e["posted"] < 7200:
                    e["must"] = False
                db.plan(e)
        s["panels"][key] = dict(
            id=mid,
            sig=sig,
            pin_checked=True,
            retry76=int(time.time()) + 120 if not f else 0,
        )
        if permanent:
            s["panels"][key]["controls"]=policy04.components(v.children)
        db.save()
        if permanent and (boards is not None or not p.get("id") or mid != p.get("id")):
            keep = next((board for board in (boards or ()) if board.id==mid),None)
            if keep is None:keep=await c.fetch_message(mid)
            for duplicate in boards or ():
                if duplicate.id == mid:
                    continue
                try:
                    await duplicate.delete()
                    logging.info("Панель %s • удалён дубль %s в %s", key, duplicate.id, c.id)
                except d.NotFound:
                    logging.info("Дубль %s уже удалён", duplicate.id)
                except d.HTTPException:
                    logging.exception("Не удалось удалить дубль %s в %s", duplicate.id, c.id)
            await community.pin(B, c, keep)
            _scanned[key] = (c.id, mid)



async def send_event(g, key):
    e = s["events"][key]
    if e["closed"]:
        return await events76.cleanup(B, g, key, e)
    if not e.get("mid") and time.time() >= (
        e["end"] if e["type"] == "Антирейд" else e["start"]
    ):
        db.finish(key, int(time.time()), True)
        db.save()
        return
    check(chan(g, "сборы"), "Канал сборов недоступен. Обновите структуру.")
    card, b = eventcard(key, e)
    mention = (
        " ".join(
            f"<@&{rid}>"
            for rid in sorted(
                access8.all_ids(s,base)
                | access8.external_ids(s)
            )
        )
        if not e["closed"]
        else ""
    )
    await publish(
        chan(g, "сборы"),
        "event" + key,
        card,
        b,
        mention
        + (" · " + d.utils.escape_mentions(e["reason"]) if e.get("reason") else "")
        + f" <t:{e['start']}:F>  →  <t:{e.get('finished', e['end'])}:F>",
        e,
    )
    mail.enqueue(B, g, key, e)


async def log(g, text):
    if chan(g, "логи"):
        await chan(g, "логи").send(text[:1800])


def roomcard(c, r):
    return (
        5,
        c.name,
        [
            ("Закрыта" if r["locked"] else "Открыта")
            + ("  /  Скрыта" if r["hidden"] else ""),
            "Владелец   " + nick(c.guild, r["owner"]),
            f"В голосе  {len(c.members)} / {c.user_limit or '∞'}",
            f"{c.bitrate // 1000} кбит/с",
        ],
    )


roomkeys = [
    "rename|Название",
    "limit|Лимит",
    "toggle|Закрыть / открыть",
    "hide|Видимость",
    "invite|Пригласить",
    "kick|Исключить",
    "ban|Блок",
    "unban|Разблокировать",
    "talk|Разговор",
    "video|Видео",
    "transfer|Передать",
    "bit|Битрейт",
    "region|Регион",
    "delete|Удалить комнату",
]


async def roomview(c, r):
    await publish(c, "room" + str(c.id), roomcard(c, r), roomkeys)


async def roomrights(c, r):
    g = c.guild
    extra = ["Гость"] if r.get("guest") else []
    ow = rights(g, s, base + extra, False, True)
    for rid in access8.all_ids(s,["Рекрут", "Основа"] + extra):
        role = g.get_role(rid)
        if role:
            ow[role].connect = not r["locked"]
            ow[role].view_channel = not r["hidden"]
            ow[role].speak = r["talk"]
            ow[role].stream = r["video"]
    for u in set(r["allowed"] + [r["owner"]] + r["blocked"]):
        m = g.get_member(int(u))
        if m and has(s, m, base + extra) and not has(s, m, staff):
            ok = u not in r["blocked"]
            ow[m] = d.PermissionOverwrite(
                view_channel=ok,
                connect=ok,
                speak=True if u == r["owner"] else None,
                stream=True if u == r["owner"] else None,
            )
    return ow


async def apply_room(c, room, changes):
    """Keep the live record unchanged if Discord refuses the overwrite."""
    await c.edit(overwrites=await roomrights(c, {**room, **changes}), reason="Bunker74:room")
    room.update(changes)
    db.save()


forms = {
    **mod74.forms,
    "wipeconfirm": ["Введите СБРОС и код из предупреждения"],
    "aiconfig": [
        "Провайдер openai, gemini, openrouter, ollama",
        "Модель",
        "Запросов в сутки на человека (1–500)",
    ],
    "newcup": arena.FIELDS,
    "quantity": ["Сколько одинаковых целей? (1–100)"],
    "create": [
        "Причина сбора (до 64 символов)",
        "Начало МСК, ДД.ММ.ГГГГ ЧЧ:ММ",
        "Длительность, минут",
        "Мест",
        "Обязательный? да / нет",
    ],
    "evfind": ["Номер сбора"],
    "limits9": ["Ракетчик / прикрытие / строитель / лутер"],
    "steam9": ["Ссылка Steam или SteamID64"],
    "black9": ["Discord ID или SteamID64", "Причина"],
    "apply": [
        "Ник и возраст",
        "Ссылка Steam или часы для ручной проверки",
        "Специализация",
        "О себе",
    ],
    "report": ["Ник игрока", "Описание и ссылка на доказательства"],
    "idea": ["Предложение"],
    "anon": ["Жалоба без имени и личных данных"],
    "answer": ["Сообщение"],
    "leave": ["Сколько дней (1–30)", "Причина"],
    "rename": ["Название комнаты"],
    "limit": ["Лимит 0–99"],
    "bit": ["Битрейт, кбит/с"],
    "region": ["Регион, например rotterdam или auto"],
    "adjust": ["ID игрока", "Изменение BP со знаком", "Причина"],
    "rates": ["BP за 10 минут", "Лимит часов (1–24)", "Минимум участников (2–10)"],
    "mark": ["Номер мероприятия", "ID игрока"],
    "exempt": ["Номер мероприятия", "ID игрока"],
    "delete": ["Введите УДАЛИТЬ"],
}
for k in [
    "guestremove",
    "guestblock",
    "guestfree",
    "invite",
    "kick",
    "ban",
    "unban",
    "transfer",
]:
    forms[k] = ["Discord ID участника"]


class Form(d.ui.Modal):
    def __init__(self, key):
        super().__init__(
            title="Создать турнир • БУНКЕР" if key == "newcup" else "БУНКЕР",
            custom_id="b8form:" + key,
            timeout=300,
        )
        self.key = key
        fields=forms[key.split(".")[0]][:]
        questions=s.get("web_questions") if key=="apply" else None
        if key=="apply":
            opt=plus.config(s)
            fields[2:]=[row["title"] for row in questions] if questions else [opt["specialty"],opt["question"]]
        for pos,x in enumerate(fields):
            custom=questions[pos-2] if pos>=2 and questions else {}
            self.add_item(
                d.ui.TextInput(
                    label=x,
                    required=custom.get("required",True),
                    default={
                        arena.FIELDS[2]: "16",
                        "Пауза между ответами · 30–3600 секунд": "30",
                    }.get(x),
                    max_length=(
                        64
                        if key.startswith("create.") and x.startswith("Причина")
                        else 500
                    ),
                    style=(
                        d.TextStyle.paragraph
                        if custom.get("kind")=="long" or x.startswith(("Описание", "Предлож", "Жалоба", "Сообщение"))
                        else d.TextStyle.short
                    ),
                )
            )

    async def on_submit(self, i):
        logging.debug("Форма передана маршрутизатору взаимодействий")


async def handle(i, key, x=None):
    k, *args = key.split(".")
    confirmed = False
    result = "обработано"
    g = i.guild
    try:
        if k == "supportdm":
            check(
                not g and len(args) == 3 and args[0] == str(s.get("guild")),
                "Откройте /support на сервере.",
            )
            return await support.route(B, i, args[1:], x)
        if k in ("yes8", "no8"):
            real, x = console8.consume(i, args[0])
            if k == "no8":
                await private_window.respond(i,
                    "Отменено. Изменений нет.", ephemeral=True
                )
                result = "отменено"
                return
            confirmed = True
            key = real
            k, *args = key.split(".")
        if k == "abort8":
            mod74.take(i, args[0])
            result = "отменено"
            return await private_window.respond(i, "Действие отменено.", ephemeral=True)
        if k == "pick8":
            k = args[0]
            key = k
            args = []
            values = i.data.get("values", [])
            check(values, "Выберите участника.")
            x = [values[0]]
        if k == "raw8":
            k = args[0]
            key = k
            args = []
            raw = True
        else:
            raw = False
        if key == "create":
            k = "formats"
        bunker.guard(B, i, k)
        community.guard(B, i, k)
        if k=="support" and not args and not running04("tickets") and s.get("support_cases"):
            args=["existing"]
        access8.authorize(s, i, k, args)
        if k=='apply' and g:
            check(licenses.recruitment_open(g.id),"Набор в клан закрыт. Новые заявки не принимаются.")
        if k == "vault9":
            check(not busy, "Идёт обслуживание. Повторите после завершения.")
            return await vault.route(B, i, args, x, confirmed)
        if k in ("support", "anon", "report", "idea"):
            check(not busy, "Обновление сервера. Повторите через минуту.")
            if k != "support":
                args = ["new", k]
                k = "support"
            return await support.route(B, i, args, x)
        if k == "notifications":
            return await wizard.notifications(B, i, args)
        if k == "settings" and args == ["clan"] and x is None:
            return await i.response.send_modal(wizard.Profile(B, g))
        if k == "settings" and args == ["recruittext"] and x is None:
            return await i.response.send_modal(wizard.RecruitmentText(B,g))
        if g and k == "mystatus" and access8.binding(s, g):
            await private_window.defer(i, ephemeral=True, thinking=True)
            result = "нет привязки"
            return await reply(
                i,
                ("Вы распознаны как Лидер. " if admin(i.user) else "")
                + access8.binding(s, g),
                ["diag|Диагностика", "repair|Проверить привязку"]
                if admin(i.user)
                else None,
            )
        if g and busy and k not in ("diag", "diagnostic", "help", "help8", "mystatus"):
            raise ValueError(
                "Идёт обслуживание сервера. Дождитесь окончания и повторите."
            )
        if (
            g
            and access8.level(s, i.user) == 2
            and k in ("formats", "desk", "review", "comms_lock")
            and not (k == "comms_lock" and args)
            and not confirmed
        ):
            seen = s.setdefault("staff_hints", {}).setdefault(str(i.user.id), [])
            if k not in seen:
                seen.append(k)
                await private_window.defer(i, ephemeral=True, thinking=True)
                return await console8.ask(
                    B,
                    i,
                    key,
                    x,
                    {
                        "alarm": "Тревога оповестит клан в канале сборов.",
                        "formats": "Выберите формат и заполните время. Сбор появится после отправки формы.",
                        "desk": "Откроется панель модерации. Наказание потребует подтверждения.",
                        "review": "Откроется очередь анкет. После решения появится следующая анкета.",
                        "comms_lock": ("Бот снимет действующее ограничение голоса." if s.get("radio")
                                       else f"Бот ограничит голос на {bunker.radio_minutes(s)} мин."),
                    }[k],
                )
        if (
            x is None
            and k == "mdreason"
            and len(args) > 1
            and args[1] == "warn"
            and not raw
        ):
            menu = d.ui.View(timeout=None)
            menu.add_item(
                console8.menu(
                    "warnreason." + args[0],
                    [(str(j), val) for j, val in enumerate(community.warnings)],
                    "Причина выговора",
                )
            )
            return await private_window.respond(i,
                "Выговор уведомляет игрока. При 3/3 будут сняты роли клана. После выбора потребуется подтверждение.",
                ephemeral=True,
                view=menu,
            )
        if x is None and k == "apply" and g and not admin(i.user):
            prior = answers76.latest(s, str(i.user.id), "apply")
            if has(s, i.user, base) and not access8.trial(s, i.user):
                return await private_window.respond(i,
                    "Вы уже в клане. Откройте /profile для просмотра своего личного дела.",
                    ephemeral=True,
                )
            if prior and not prior[1]["closed"]:
                await private_window.defer(i, ephemeral=True, thinking=True)
                return await answers76.status(B, i, str(i.user.id))
        if (
            x is None
            and k == "mdedit"
            and len(args) > 1
            and args[1] in ("role", "remove")
        ):
            choices = [
                (str(n), r)
                for n, r in enumerate(jobs + ["Основа", "Рекрут"])
                if g.get_role(s["roles"].get(r, 0))
            ]
            check(choices, "Роли не настроены. Проверьте /settings.")
            view = d.ui.View(timeout=None)
            view.add_item(
                console8.menu(
                    "role8." + args[0] + "." + args[1], choices, "Игровая роль"
                )
            )
            return await private_window.respond(i,
                "Выберите роль, затем укажите причину.", ephemeral=True, view=view
            )
        if k == "role8":
            name = (jobs + ["Основа", "Рекрут"])[int(i.data["values"][0])]
            form = Form("mdedit." + ".".join(args))
            form.children[0].default = name
            return await i.response.send_modal(form)
        if (
            not raw
            and x is None
            and k
            in (
                "invite",
                "transfer",
                "ban",
                "kick",
                "unban",
                "guestblock",
                "guestremove",
                "guestfree",
                "lookup",
            )
        ):
            view = buttons(f"raw8.{k}|Ввести ID вручную")
            view.add_item(
                d.ui.UserSelect(
                    custom_id="b7:pick8." + k, placeholder="Участник сервера"
                )
            )
            return await private_window.respond(i,
                embed=health8.embed(
                    "Кого выбрать?", "Выберите участника или введите ID вручную."
                ),
                ephemeral=True,
                view=view,
            )
        if k in ("mark", "exempt") and x is None:
            if not args or args[0] != "save":
                return await events76.picker(B, i, k, args)
            x = [args[1], ",".join(i.data.get("values", []))]
        if x is None and k in forms:
            result = "форма открыта"
            return await i.response.send_modal(Form(key))
        if k in forms:
            size=2+len(s['web_questions']) if k=='apply' and s.get('web_questions') else len(forms[k])
            check(len(x) == size, "Форма устарела. Откройте её заново.")
        await private_window.defer(i,
            ephemeral=True, thinking=k not in ("guestyes", "guestno")
        )
        if k == "settings" and args:
            if args == ["clan"]:
                return await wizard.profile(B, i, x)
            if args[0] in ('recruit','recruitopen','recruitclose','recruittext'):
                return await wizard.recruitment(B,i,{'recruit':[], 'recruitopen':['open'], 'recruitclose':['close'], 'recruittext':['text']}[args[0]],x)
            return await wizard.dashboard(B, i, args[0])
        if k == "setup" and not args and not confirmed:
            return await console8.setup_wizard(B, i, [], x, confirmed)
        if k in community.keys:
            return await community.route(B, i, k, args, x, confirmed)
        if k in bunker.keys:
            return await bunker.route(B, i, k, args, x, confirmed)
        if k in console8.special:
            result = "интерфейс"
            value = await console8.route(B, i, k, args, x, confirmed)
            result = "запрос обработан"
            return value
        if (
            k in ("stop", "cancel")
            and g
            and args
            and s["events"].get(args[0], {}).get("type") == "Антирейд"
            and len(args) == 1
        ):
            check(
                not s["events"][args[0]]["closed"],
                "Тревога уже завершена. Итог находится в архиве.",
            )
            return await reply(
                i,
                "Выберите результат",
                (
                    [f"cancel.{args[0]}.0|Ложная тревога"]
                    if k == "cancel"
                    else [
                        f"stop.{args[0]}.{n}|{v}"
                        for n, v in enumerate(
                            ["База защищена", "База потеряна", "Противник отступил"]
                        )
                    ]
                ),
            )
        if (
            g
            and not confirmed
            and (
                k in console8.danger
                or k in ("stop", "cancel")
                or k == "mdlock"
                and args
            )
        ):
            result = "ожидается подтверждение"
            labels = {
                "wipeconfirm": "Полный необратимый сброс",
                "upgrade": "Применить структуру и права каналов",
                "delete": "Удалить голосовой канал",
                "job": "Принять в клан",
                "approve": "Одобрить отпуск",
                "adjust": "Изменить BP",
                "kick": "Отключить от комнаты",
                "ban": "Закрыть доступ в комнату",
                "transfer": "Передать комнату",
                "stop": "Завершить событие",
                "cancel": "Отменить событие",
                "alarm": "Объявить антирейд",
                "deny": "Закрыть обращение",
                "guestblock": "Заблокировать гостя",
                "guestremove": "Снять роль гостя",
                "rates": "Изменить тарифы",
            }
            desc = (
                labels.get(k, k)
                + " · "
                + str(getattr(getattr(i, "channel", None), "name", "сервер"))
                + "\n"
                + " · ".join(args + ([] if k == "wipeconfirm" else (x or [])))
            )
            return await console8.ask(B, i, key, x, desc)
        if (
            k == "apply"
            and not bunker.islink(x[1])
            and not x[1]
            .lower()
            .replace("часов", "")
            .replace("ч", "")
            .replace(" ", "")
            .isdecimal()
        ):
            raise ValueError(
                "Укажите число часов в Rust, например 1200, или ссылку steamcommunity.com/profiles/SteamID64."
            )
        if (
            k in access8.hot
            or k
            in (
                "apply",
                "approve",
                "accept",
                "bind8",
                "setup",
                "wipe",
                "idea",
                "anon",
                "report",
                "leave",
            )
        ) and not health8.writable(db.db):
            raise ValueError(
                "База временно недоступна для записи. Закройте вторую копию бота и проверьте /diag."
            )
        if not admin(i.user):
            access8.cool(i.user.id, k, args)
        if k in (
            "apply",
            "idea",
            "anon",
            "report",
            "leave",
            "job",
            "deny",
            "approve",
            "interview",
            "withdraw",
            "accept",
        ):
            gate = answers76.cases
        elif k in {row.split("|")[0] for row in roomkeys}:
            gate = access8.gate("transfer", i.user.id)
        elif k in access8.hot:
            gate = access8.gate(k, i.user.id)
        else:
            gate = None
        if gate:
            async with gate:
                access8.authorize(s, i, k, args)
                if (
                    g
                    and k in ("job", "approve", "deny", "interview", "accept")
                    and args
                ):
                    z = s["cases"].get(args[0])
                    target = g.get_member(int(z["u"])) if z else None
                    if target and access8.level(s, target) >= 2 and not admin(i.user):
                        raise ValueError("Обращение руководителя рассматривает Лидер.")
                await act(i, k, args, x or [])
        else:
            await act(i, k, args, x or [])
        try:
            if not g or access8.level(s, i.user) < 2:
                journal.action(i, k, args, x or [])
        except Exception:
            logging.exception("Журнал действия")
    except Exception as exc:
        result = "отказ · " + answers76.reason(k, exc)[:220]
        await answers76.error(B, i, k, exc)
    finally:
        if g and access8.level(s, i.user) >= 2:
            bunker.audit(B, i, k, args, result)
        try:
            db.save()
        except Exception:
            logging.exception("Не удалось сохранить состояние")
            await health8.alert(
                B,
                g,
                "Сохранение",
                "Запись базы не подтверждена.",
                "Проверьте свободное место и доступ к data. Не повторяйте списание.",
            )


async def act(i, k, args, x):
    g = i.guild
    u = str(i.user.id)
    t = int(time.time())
    if k == "mdappeal" and not busy:
        return await mod74.run(B, i, k, args, x)
    if not g:
        check(k == "answer" and not busy)
        case = s["cases"][args[0]]
        check(case["u"] == u and not case["closed"])
        c = bot.get_channel(case["c"])
        await c.send("Автор: " + x[0])
        return await reply(i, "Ответ передан.")
    check(g.id == s["guild"], access8.binding(s, g))
    roster(g)
    if has(s, i.user, base):
        db.online.add(u)
    p = db.user(u)
    mod = (k in access8.STAFF and access8.decision(s,i.user,k) is True) or has(s, i.user, staff) or (
        access8.raid_lead(s, i.user) and k in ("alarm", "formats", "create")
    )
    if k == "upgrade" and admin(i.user) and install74.fingerprint() != install74.loaded:
        raise ValueError(
            "Файлы обновлены на диске. Перезапустите START.bat, чтобы загрузить код для всех серверов."
        )
    if k in ("upgrade", "snapshot", "wipe", "wipeconfirm"):
        return await install74.execute(B, i, k, args, x)
    check(not busy and "rebuild" not in s, "Идёт обслуживание сервера")
    if k == "mystatus":
        return await answers76.status(B, i, u)
    if k == "withdraw":
        return await answers76.withdraw(B, i, u, args)
    if k in (
        "weekly",
        "mineweek",
        "evarchive",
        "evfind",
        "evdetail",
        "evexport",
        "evtrail",
    ):
        check(u in db.online, "Статистика доступна составу клана.")
        return await events76.display(B, i, k, args, x, mod, u)
    if k in ("vote", "stop", "cancel", "list", "attendance", "extend", "recall"):
        check(
            args and args[0] in s["events"],
            "Такого сбора нет. Откройте актуальное объявление в «сборы».",
        )
    if k.startswith("ai"):
        return await core74.run(B, i, k, args, x)
    if k in mod74.commands:
        return await mod74.run(B, i, k, args, x)
    if k == "logmode":
        check(admin(i.user))
        if args:
            s["logmode"] = args[0]
        return await reply(
            i,
            "Режим журнала • " + s.get("logmode", "normal"),
            [
                "logmode.minimal|Минимальный",
                "logmode.normal|Оптимальный",
                "logmode.debug|Диагностика",
            ],
        )
    if k == "guestinfo":
        try:
            graphic = {
                "file": guests.gif(await render_budget.render(guests.cards73.gate, False))
            }
        except Exception:
            logging.exception("Гостевая GIF")
            graphic = {}
        return await private_window.follow(i,
            "Общайтесь уважительно. Без травли, спама, публикации чужих личных данных и материалов 18+. https://discord.com/guidelines",
            ephemeral=True,
            **graphic,
        )
    if k.startswith("guest"):
        return await guests.run(i, k, args, x, db, journal, buttons, reply)
    if k == "record":
        return await journal.record(i, args, reply)
    if k == "journal":
        if args and args[0] == "export":
            return await journal.export_text(i)
        text, b = await journal.menu(i, args, levelcard)
        return await reply(i, text, b)
    if k == "rules":
        return await reply(
            i,
            f"Голос +{s['voice'][0]} BP за 10 минут. Нужно активных участников: {s['voice'][2]}. Без АФК, мута и отключённых наушников. Лимит {s['voice'][1]} ч. Для награды за сбор нажмите кнопку и проведите половину события (до 30 мин) в канале, указанном в сборе.",
        )
    if k in ["apply", "report", "anon", "idea", "leave"]:
        if k=='apply':
            check(licenses.recruitment_open(g.id),"Набор в клан закрыт. Новые заявки не принимаются.")
        if k=="apply" and s.get("web_questions"):
            questions=s["web_questions"]
            check(len(x)==len(questions)+2,"Вопросы изменились. Откройте анкету ещё раз.")
            from bunker_recruitment import custom_answer
            for idx,row in enumerate(questions,2):
                x[idx]=row["title"]+" · "+custom_answer(row,x[idx])
        check(
            all(value.strip() for value in x),
            "Заполните все поля. Строки с одними пробелами не принимаются.",
        )
        if k == "apply":
            plus.screening(B,i,x)
            previous = db.user(u).get("steam9")
            steam = await bunker.application(B, i, x)
            check(licenses.recruitment_open(g.id),"Набор в клан закрыт. Новые заявки не принимаются.")
            if plus.config(s)["blockvac"] and not admin(i.user):
                check("vac" in steam and not steam["vac"] and not steam["game"],"Нужен открытый Steam без VAC и игровых блокировок.")
            if s.get("clan") and not admin(i.user):
                minimum = s["clan"]["hours"]
                check(
                    x[1].isdecimal() and int(x[1]) >= minimum,
                    f"Для вступления нужно {minimum} ч в Rust. Проверьте часы или уточните условия у штаба.",
                )
            if admin(i.user):
                if previous is None:
                    db.user(u).pop("steam9", None)
                else:
                    db.user(u)["steam9"] = previous
            hours = x[1].lower().replace("часов", "").replace("ч", "").replace(" ", "")
            check(
                hours.isdecimal(),
                "В поле «Часы в Rust» введите число, например 1200. Анкета не отправлена.",
            )
        if k == "leave":
            check(u in db.online, "Отпуск доступен только участникам клана.")
            check(1 <= int(x[0]) <= 30, "Укажите срок от 1 до 30 дней.")
        if k == "apply":
            if admin(i.user):
                return await reply(
                    i,
                    "Тестовая заявка принята. Данные не отправлены в очередь и роли не изменены.\n"
                    + " · ".join(x),
                    ["apply|Повторить проверку"],
                )
            check(u not in db.online or access8.trial(s, i.user), "Вы уже в составе")
        check(
            not any(
                z["u"] == u and z["type"] == k and not z["closed"]
                for z in s["cases"].values()
            ),
            "У вас уже есть открытое обращение этого типа. Номер и статус доступны через /status.",
        )
        a = db.uid()
        label = {
            "apply": "заявка",
            "anon": "анонимная",
            "report": "жалоба",
            "idea": "идея",
            "leave": "отпуск",
        }[k]
        ow = rights(g, s, staff, False, True)
        if k != "anon":
            ow[i.user] = d.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True,
            )
        else:
            await i.user.send(
                f"Проверка личных сообщений перед регистрацией обращения №{a}. Дождитесь подтверждения в Discord."
            )
        target_cat = (
            guests.ZONE
            if guests.guest(s, i.user)
            else ("СОБЕСЕДОВАНИЯ" if k == "apply" else "ТИКЕТЫ")
        )
        check(
            g.get_channel(s["cats"].get(target_cat, 0)),
            "Раздел обращений недоступен. Заявка не создана. Штабу нужно восстановить категорию.",
        )
        c = await g.create_text_channel(
            label + "-" + a,
            reason="Bunker74:ticket",
            category=g.get_channel(
                s["cats"][
                    (
                        guests.ZONE
                        if guests.guest(s, i.user)
                        else ("СОБЕСЕДОВАНИЯ" if k == "apply" else "ТИКЕТЫ")
                    )
                ]
            ),
            overwrites=ow,
        )
        s["cases"][a] = dict(
            u=u,
            type=k,
            c=c.id,
            signal="На рассмотрении",
            created=t,
            closed=False,
            days=int(x[0]) if k == "leave" else 0,
        )
        b = [f"deny.{a}|Закрыть"]
        if k == "anon":
            b.append(f"answer.{a}|Ответить")
        if k == "leave":
            b.append(f"approve.{a}|Одобрить")
        if k == "apply":
            b.extend([f"accept.{a}|Принять", f"interview.{a}|Собеседование"])
        z = s["cases"][a]
        if k == "apply":
            z.update(steam=steam, summary=" · ".join(x)[:1200])
        z["delivery"] = {
            "text": ("Анонимно" if k == "anon" else i.user.mention)
            + "\n"
            + "\n".join(x)[:1850],
            "buttons": b,
        }
        db.save()
        await answers76.deliver(B, g, a, z)
        if z.get("delivery"):
            return await reply(
                i,
                f"Обращение №{a} сохранено. Доставка в штаб задерживается. Повторно отправлять не нужно.",
                ["mystatus|Статус"],
            )
        return await reply(
            i,
            (f"Заявка №{a} передана" if k == "apply" else f"Обращение №{a} передано")
            + " в штаб. Статус можно проверить через /status.",
            ["mystatus|Проверить статус"],
        )
    if k in ["deny", "approve", "accept", "answer", "job", "interview"]:
        a = args[0]
        z = s["cases"][a]
        check(mod, "Обращения рассматривает штаб.")
        check(
            z["c"] == i.channel_id, "Используйте кнопки в канале конкретного обращения."
        )
        check(not z["closed"], "Обращение уже закрыто. Решение — " + z["signal"])
        m = g.get_member(int(z["u"]))
        if k in ("accept", "job"):
            bunker.checklist(s, str(z["u"]), z.get("steam", {}).get("id"))
            verified = s.get("verified9", {}).get(str(z["u"]))
            check(
                not verified or verified == z.get("steam", {}).get("id", verified),
                "Подтверждён другой Steam. Проверьте заявку заново.",
            )
        if k == "answer":
            check(m, "Автор покинул сервер. Ответ не отправлен.")
            await m.send(f"Штаб #{a} · " + x[0], view=buttons(f"answer.{a}|Ответить"))
            return await reply(i, "Передано")
        if k == "interview":
            check(
                m,
                "Кандидат покинул сервер. Собеседование не создано. Дождитесь его возвращения или закройте заявку.",
            )
            check(not g.get_channel(z.get("voice", 0)), "Собеседование уже создано")
            c = await g.create_voice_channel(
                "Собеседование " + a,
                reason="Bunker74:ticket",
                category=i.channel.category,
                overwrites=i.channel.overwrites,
            )
            z.update(voice=c.id, signal="Собеседование", operator=i.user.display_name)
            db.save()
            return await private_window.follow(i, c.mention)
        if k == "accept":
            check(m, "Кандидат больше не на сервере. Роли не изменены.")
            return await reply(
                i, "Специализация", [f"job.{a}.{j}|{v}" for j, v in enumerate(jobs)]
            )
        if k == "job":
            check(
                0 <= int(args[1]) < len(jobs),
                "Список специализаций изменился. Откройте «Принять» снова.",
            )
            check(
                z["type"] == "apply" and m,
                "Кандидат покинул сервер или заявка недоступна.",
            )
            assigned = [g.get_role(s["roles"].get(role, 0)) for role in ("Рекрут",jobs[int(args[1])])]
            check(all(r and r.is_assignable() and not r.permissions.value for r in assigned),
                  "Проверьте основные роли для выдачи, их права и положение ниже бота.")
            await dispatch.send(
                m.add_roles,
                *assigned,
                reason="Bunker74:ticket",
            )
            if guests.guest(s, m):
                await m.remove_roles(
                    g.get_role(s["roles"]["Гость"]), reason="Bunker74:ticket"
                )
        if k == "approve":
            check(z["type"] == "leave")
            db.user(z["u"])["leave"] = t + 86400 * z["days"]
            for e in s["events"].values():
                if not e["closed"] and e["start"] < db.user(z["u"])["leave"]:
                    e["free"].append(z["u"])
        if z["type"]=="apply":
            plus.decision(s,z,k=="job",i.user.id)
            if k == "job":
                db.user(z["u"])["joined12"] = t
        z.update(
            closed=True,
            signal={"job": "Принят в клан", "approve": "Одобрено"}.get(k, "Закрыто"),
            operator=i.user.display_name,
            finished=t,
        )
        db.save()
        if k == "job":
            await community.welcome(B, m, i.channel)
        if g.get_channel(z.get("voice", 0)):
            await g.get_channel(z["voice"]).delete(reason="Bunker74:ticket")
        if m and z["type"] != "anon":
            await i.channel.set_permissions(m, overwrite=None, reason="Bunker74:ticket")
        await i.channel.edit(name="закрыт-" + a, reason="Bunker74:ticket")
        await i.channel.send("Закрыто · " + i.user.mention)
        if z["type"] == "apply":
            return await community.queue(B, i, f"Обращение №{a} · " + z["signal"])
        return await reply(i, f"Обращение №{a} · " + z["signal"])
    if k in [b.split("|")[0] for b in roomkeys]:
        c = i.channel
        r = s["rooms"].get(str(c.id))
        check(
            r
            and (u == r["owner"] or mod)
            and (u in db.online or (r.get("guest") and guests.guest(s, i.user))),
            "Управлять комнатой может её владелец или штаб. Если комната удалена, создайте новую.",
        )
        if k == "delete":
            check(
                x[0] == "УДАЛИТЬ",
                "Удаление отменено. Для подтверждения введите УДАЛИТЬ.",
            )
            await c.delete(reason="Bunker74:room")
            if str(c.id) in s["rooms"]:
                live74.room(B, c, "Закрыта")
            s["rooms"].pop(str(c.id), None)
            return await reply(i, "Удалено")
        if k == "rename":
            await c.edit(name=x[0][:80])
        if k == "limit":
            check(0 <= int(x[0]) <= 99, "Лимит от 0 до 99. Ноль снимает ограничение.")
            await c.edit(user_limit=int(x[0]))
        if k == "bit":
            check(
                8 <= int(x[0]) <= g.bitrate_limit / 1000,
                f"Допустимый битрейт от 8 до {g.bitrate_limit // 1000} кбит/с.",
            )
            await c.edit(bitrate=int(x[0]) * 1000)
        if k == "region":
            await c.edit(rtc_region=None if x[0] == "auto" else x[0])
        changes = {}
        if k in ["toggle", "hide", "talk", "video"]:
            f = {"toggle": "locked", "hide": "hidden"}.get(k, k)
            changes[f] = not r[f]
        if k in ["invite", "kick", "ban", "unban", "transfer"]:
            v = x[0]
            m = g.get_member(int(v))
            check(
                m
                and (v in db.online or (r.get("guest") and guests.guest(s, m)))
                and v != r["owner"],
                "Проверьте ID и роль участника. Нельзя выбрать владельца комнаты.",
            )
            if k in ["kick", "ban"]:
                check(
                    not has(s, m, staff),
                    "Участника штаба нельзя исключить через панель комнаты.",
                )
            if k in ["transfer", "kick"]:
                check(m in c.members, "Этот участник сейчас не в вашей комнате.")
            if k == "transfer":
                check(
                    not any(
                        z["owner"] == v and bool(z.get("guest")) == bool(r.get("guest"))
                        for z in s["rooms"].values()
                    ),
                    "Уже есть комната",
                )
                changes["owner"] = v
            if k == "invite" and v not in r["allowed"]:
                changes["allowed"] = [*r["allowed"],v]
            if k == "ban" and v not in r["blocked"]:
                changes["blocked"] = [*r["blocked"],v]
            if k in ["unban", "invite", "transfer"] and v in r["blocked"]:
                changes["blocked"] = [uid for uid in r["blocked"] if uid != v]
            if k in ["kick", "ban"] and m in c.members:
                await m.move_to(None)
        if changes:
            await apply_room(c, r, changes)
        live74.room(B, c, dict(z.split("|") for z in roomkeys)[k], i.user.display_name)
        return await reply(i, "Настройки применены")
    tournament_admin = k in ("newcup","cups","cup") and cup_control.manager(s,g,i.user,None if k=="newcup" else s.get("cup"))
    check(u in db.online or tournament_admin, "Требуется роль участника клана")
    if k == "newcup":
        check(mod or tournament_admin)
        async with cup_control.lock:
            c = cup_control.create(B,g,u,x)
        # Publish the registration card before returning the interaction. The
        # service keeps the saved cup state and records a retry on a Discord
        # transport failure, so this does not create a second tournament.
        await cup_control.service(B,g)
        return await reply(i, "Турнир сохранён. Регистрация появится в канале «турниры». "
                           "До старта выберите серию игр. Судей и призы можно настроить в веб-панели.",
                           [f"cup.{c['id']}.manage|Управление турниром"])
    if k == "cups":
        check(mod or tournament_admin)
        items = s.get("cups", []) + ([s["cup"]] if s.get("cup") else [])
        return await reply(
            i,
            "\n".join(
                f"#{c['id']} • {c['name']} • <t:{c['start']}:d> • "
                + (
                    arena.label(c, c["rounds"][-1][0])
                    if c["phase"] == "done"
                    else {
                        "open": "Запись",
                        "live": "Идёт",
                        "preparing": "Подготовка комнат",
                        "short": "Мало игроков",
                        "cancelled": "Отменён",
                    }[c["phase"]]
                )
                for c in items[-12:][::-1]
            )
            or "Пока нет турниров",
            [f"cup.{s['cup']['id']}.manage|Управление турниром"] if s.get("cup") and tournament_admin else [],
        )
    if k == "cup":
        async with cup_control.lock:
            access8.authorize(s,i,k,args)
            member=g.get_member(i.user.id)
            check(member,"Участник недоступен.")
            msg, opts = cup_control.operate(B,g,s.get("cup"),u,member.display_name,args,
                                            cup_control.manager(s,g,member,s.get("cup")))
        if len(args) > 1 and args[1] in ("win", "disqualify", "revert"):
            # Move the players and rebuild the next match room before the
            # interaction is acknowledged. The periodic service remains the
            # recovery path if Discord is temporarily unavailable.
            await cup_control.service(B,g,match_only=True)
        return await reply(i, msg, opts)
    if k == "archive":
        a = s["archive"]
        return await reply(
            i,
            "\n".join(
                f"{at}  •  "
                + ", ".join(f"{nick(g, user)} {pts} BP" for user, pts in arr[:3])
                for at, arr in list(a.items())[-10:]
            )
            or "Нет завершённых вайпов",
        )
    if k in ("calc", "arcade"):
        return await reply(
            i,
            "Rust PC · Выберите цель, затем введите количество. Стены считаются с прочной стороны.",
            raid.menu(),
        )
    if k == "quantity":
        return await reply(
            i,
            "Четыре альтернативы для целых целей без урона соседним объектам. Разрывные патроны — Assault Rifle, изготовление парами. Данные RustClash Wiki.",
            ["calc|Другой расчёт"],
            raid.calc(int(args[0]), int(x[0])),
        )
    if k in ("pause", "silence"):
        vc = g.voice_client
        check(
            vc and i.user.voice and i.user.voice.channel == vc.channel,
            "Зайдите в Музыку при воспроизведении",
        )
        if k == "silence":
            await vc.disconnect()
        elif vc.is_paused():
            vc.resume()
        else:
            check(vc.is_playing(), "Сейчас ничего не воспроизводится.")
            vc.pause()
        return await reply(
            i,
            "Воспроизведение остановлено."
            if k == "silence"
            else "Пауза."
            if vc.is_paused()
            else "Воспроизведение продолжено.",
        )
    if k == "back":
        check(p["leave"] > t, "Сейчас у вас нет активного отпуска.")
        p["leave"] = 0
        return await reply(
            i, "Отпуск завершён. Начисления за активность снова доступны."
        )
    if k == "me" and args:
        return await player_menu.show(B, i, args)
    if k in ("me", "preview"):
        v = i.user.voice
        status = "Вне голоса"
        if p["leave"] > t:
            status = "Отпуск"
        elif v and v.channel:
            if v.channel == chan(g, "АФК") or v.channel == g.afk_channel:
                status = "АФК"
            elif not voiceok(i.user):
                status = "Микрофон или звук отключён"
            elif v.channel.id not in eligible(g):
                status = "Канал без BP"
            elif len(activeids(v.channel, t)) < s["voice"][2]:
                status = "Ожидание участников"
            elif daily(p, t)["voice"] >= s["voice"][1] * 3600:
                status = "Лимит достигнут"
            else:
                status = f"Активен · до BP {600 - daily(p, t)['voice'] % 600} сек."
        n = lvl(p["xp"])
        skin = int(args[0]) if k == "preview" else p.get("skin", 3)
        check(0 <= skin < 36)
        owned = skin in p.get("owned", [3])
        chosen, frame, profile_rows = player_menu.card(s, u, i.user.roles)
        return await reply(
            i,
            card=(
                skin % 9,
                nick(g, u),
                [
                    status,
                    *(
                        [
                            f"Steam · {p['steam9']['hours']} ч RUST · {'подтверждено' if s.get('verified9', {}).get(u) == p['steam9']['id'] else 'без подтверждения'}"
                        ]
                        if p.get("steam9")
                        else []
                    ),
                    f"#{db.rank(u)}   /   {p['bp']} BP   /   {p['scrap']} скрапа",
                    f"LV {n}   {chosen}  •  {p['xp']} XP",
                    f"Голос  {clock(p['sec'])}    /    Рейды  {p['raids']}",
                    f"События  {p['events']}    /    Неявки  {p['miss']}",
                    f"Контракты  {p['contracts']}",
                    *profile_rows,
                ],
                0,
                skin,
                None,
                None,
                frame,
            ),
            text=themes.name(skin) if k == "preview" else "",
            b=(
                [
                    f"equip.{skin}.{p.get('revision12', 0)}.{day(t)}|"
                    + (
                        "Применить"
                        if owned
                        else f"Купить за {themes.price(skin)} и применить"
                    ),
                    f"shop.{skin // 9}|К каталогу",
                ]
                if k == "preview"
                else player_menu.MENU
            ),
        )
    if k in ("shop", "skin"):
        page = int(args[0]) if args and k == "shop" else 0
        return await reply(
            i,
            f"{themes.palettes[page][0]} • {page + 1}/4 · Баланс {p['scrap']} скрапа. Выберите тему для просмотра. ✓ — уже куплена.",
            themes.page(p, page),
        )
    if k == "equip":
        if len(args) == 3 and args[1].isdigit():
            import bunker_player
            bunker_player.commit(B, g, u, "skin", args[0], int(args[1]), args[2])
        else:
            check(len(args) == 1, "Откройте каталог заново.")
            themes.equip(db, u, int(args[0]))
        return await reply(
            i,
            "Выбрано • " + themes.name(int(args[0])),
            ["me|Личное дело", "shop|Каталог"],
        )
    if k == "log":
        return await reply(i, "\n".join(p["log"][:20]) or "Операций пока нет")
    if k == "daily":
        a = daily(p, t)
        lines = []
        for j, (f, target, name, b, sc) in enumerate(db.jobs(t)):
            value = min(a[f], target)
            fmt = clock if f in ["voice", "group"] else str
            lines += [
                name
                + " · "
                + ("Готово" if j in a["done"] else fmt(value) + " / " + fmt(target)),
                f"+{b} BP   /   +{sc} скрапа",
            ]
        return await reply(
            i,
            b=["table.contracts.0|Топ исполнителей"],
            card=(7, "МОИ КОНТРАКТЫ", lines),
        )
    if k == "place":
        return await reply(
            i,
            card=(
                3,
                "МОИ ПОЗИЦИИ",
                [nick(g, u)]
                + [
                    f"{label}    #{db.rank(u, f)} из {len(db.online)}"
                    for f, label in zip(
                        ["bp", "xp", "sec", "raids", "contracts"],
                        ["Очки", "Опыт", "Голос", "Рейды", "Контракты"],
                    )
                ],
            ),
        )
    if k == "top":
        f = args[0]
        n = lvl(p["xp"])
        a = daily(p, t)
        content = {
            "bp": (
                0,
                "ОЧКИ ВАЙПА",
                [
                    f"{p['bp']} BP   /   место #{db.rank(u)}",
                    f"Голос   +{s['voice'][0]} BP за 10 минут",
                    "За рейд с явкой   +60 BP при принятии",
                    "Штрафы указаны в каждом сборе",
                    "При вайпе BP обнуляются",
                ],
            ),
            "xp": (
                9,
                "УРОВНИ",
                [
                    f"Уровень {n}   /   {title(n)}   /   {p['xp']} XP",
                    f"До уровня {n + 1}   {125 * ((n + 1) ** 2 - 1) - p['xp']} XP",
                    "5 Новобранец   •   10 Боец   •   15 Рейдер",
                    "25 Ветеран   •   35 Специалист   •   50 Элита",
                    "75 Легенда острова   •   100 Хозяин пустоши",
                    "150 Призрак бункера   •   200 Абсолют",
                    "Опыт сохраняется после вайпа",
                ],
            ),
            "sec": (
                6,
                "ГОЛОС",
                [
                    f"Сегодня  {clock(a['voice'])} из {s['voice'][1]} ч",
                    f"Вайп  {clock(p['sec'])}  •  место #{db.rank(u, 'sec')}",
                    f"Нужно активных участников  {s['voice'][2]}",
                    "Мут, отключённый звук и АФК — пауза",
                    "База, Рейд, Музыка и приваты",
                ],
            ),
            "raids": (
                1,
                "БОЕВЫЕ ВЫХОДЫ",
                [
                    f"Рейды и антирейды   {p['raids']}",
                    f"Все мероприятия   {p['events']}",
                    f"Неявки со штрафом   {p['miss']}",
                    "Нужны ответ и явка в указанный войс",
                    "Половина события, максимум 30 минут",
                ],
            ),
        }
        if f == "contracts":
            return await act(i, "daily", [], [])
        return await reply(
            i,
            b=(
                ["rules|Правила начислений", "log|История BP"]
                if f == "bp"
                else [f"table.{f}.0|Сравнить участников"]
            ),
            card=content[f],
        )
    if k == "table":
        return await reply(
            i,
            b=boardbuttons(args[0], int(args[1])),
            card=board(g, args[0], int(args[1])),
        )
    if k in ("vote", "attendance"):
        key = args[0]
        e = s["events"][key]
        if k == "attendance":
            state = events76.personal(e, u)
            if not e["closed"] and t >= e["start"]:
                if e["votes"].get(u, 4) >= 2:
                    state += (
                        "\nДля зачёта нужен подтверждённый ответ. Обратитесь в штаб."
                    )
                elif not i.user.voice or i.user.voice.channel != chan(
                    g, e.get("room", "Рейд")
                ):
                    state += "\nВойдите в канал «" + e.get("room", "Рейд") + "»."
                elif not voiceok(i.user):
                    state += "\nУчёт приостановлен. Включите микрофон и звук, проверьте серверный мут."
                elif p["leave"] > t:
                    state += "\nДействует отпуск. Завершите его через панель «отпуск»."
                else:
                    state += "\nВремя засчитывается."
            return await reply(i, state)
        check(e.get("mid"), "Сбор ещё не опубликован. Дождитесь объявления.")
        changed = db.vote(key, u, int(args[1]), t)
        if e["votes"].get(u,4)<2:
            e.setdefault("reactions",{}).setdefault(u,t)
        db.save()
        text = (
            ("Ответ сохранён" if changed else "Этот ответ уже записан")
            + f" · №{key} · "
            + events76.status(e, u)
        )
        db.user(u)["seen9"] = t
        if e["votes"][u] >= 2:
            e.get("squad", {}).pop(u, None)
            e.get("ready9", {}).pop(u, None)
        if e["votes"][u] < 2:
            text += (
                "\nКанал «"
                + e.get("room", "Рейд")
                + "» · начало <t:"
                + str(e["start"])
                + ":F>."
            )
        elif e["votes"][u] == 3:
            text += "\nПри освобождении места очередь обновится автоматически. За резерв штрафа нет."
        elif e["must"] and u not in e["free"] and not e["gap"]:
            text += f"\nПри завершении возможен штраф {e['rate'][2]} BP."
        else:
            text += "\nЗа этот отказ штрафа нет."
        if u in e["free"]:
            text += "\nВы освобождены от штрафов."
        if t < e["start"]:
            text += "\nДо начала можно изменить ответ в карточке."
        return await reply(i, text, [f"attendance.{key}|Моя явка"])
    if k == "list":
        e = s["events"][args[0]]
        page = int(args[1]) if len(args) > 1 else 0
        subset = list(e["votes"].items())[page * 15 : page * 15 + 15]
        return await reply(
            i,
            "\n".join(
                f"{nick(g, v)} · {['Да', 'На базе' if e['type'] == 'Антирейд' else 'Опоздает', 'Нет', 'Резерв'][r]} · {e['seconds'].get(v, 0) // 60} мин"
                for v, r in subset
            )
            or "Пока нет ответов",
            events76.pages("list." + args[0], page, (len(e["votes"]) + 14) // 15),
        )
    check(
        mod or (k == "alarm" and access8.raid_member(s, i)),
        "Это действие доступно штабу. Участники отвечают кнопками в канале «сборы».",
    )
    if k == "formats":
        return await reply(
            i,
            "Собрание и общий сбор проходят в «Базе». Входить в Rust не нужно. Остальные события проходят в «Рейде».",
            [
                f"create.{name}|"
                + (
                    {
                        "Сбор": "Общий сбор · Discord",
                        "Собрание": "Собрание · Discord",
                    }.get(name, name)
                )
                for name in rates
                if name != "Антирейд"
            ],
        )
    if k in ("alarm", "create"):
        room = "База" if k=="create" and args[0] in ("Сбор", "Собрание") else "Рейд"
        problem = plus.calendar_problem(B,g,room,action=k)
        check(not problem, problem)
        if k == "alarm":
            prev = next(
                (
                    (key, e)
                    for key, e in s["events"].items()
                    if e["type"] == "Антирейд" and not e["closed"]
                ),
                None,
            )
            if prev:
                return await reply(
                    i,
                    f"Антирейд №{prev[0]} уже создан. "
                    + (
                        "Объявление опубликовано."
                        if prev[1].get("mid")
                        else "Публикация ожидает доставки."
                    ),
                    [f"evdetail.{prev[0]}|Открыть"],
                )
            check(t>=s.get("next_alarm",0),"Тревога уже объявлялась. Дождитесь окончания паузы.")
            s["next_alarm"]=t+plus.config(s)["alarm"]
            key = db.create("Антирейд", t, 60, 99, False, t)
        else:
            kind = args[0]
            check(x[0].strip(), "Укажите причину")
            check(kind in rates and kind != "Антирейд", "Неизвестный тип")
            start = int(
                datetime.strptime(x[1], "%d.%m.%Y %H:%M")
                .replace(tzinfo=MSK)
                .timestamp()
            )
            check(t < start, "Укажите будущее время по Москве. Событие не создано.")
            check(1 <= int(x[2]) <= 720, "Длительность от 1 до 720 минут.")
            check(1 <= int(x[3]) <= 500, "Укажите от 1 до 500 мест.")
            check(
                x[4].lower() in ("да", "нет"),
                "В поле обязательности введите «да» или «нет».",
            )
            key = db.create(kind, start, int(x[2]), int(x[3]), x[4].lower() == "да", t)
            s["events"][key].update(
                reason=" ".join(x[0].split()),
                room="База" if kind in ("Сбор", "Собрание") else "Рейд",
            )
        e = s["events"][key]
        e.update(creator=i.user.display_name, creator_id=u, created=t, mail=None)
        db.save()
        try:
            await send_event(g, key)
        except Exception:
            logging.exception("Публикация сбора %s", key)
            return await reply(
                i,
                f"Сбор №{key} сохранён. Публикация не подтверждена. Проверьте права в «сборы». Бот повторит попытку. Не создавайте дубль.",
                [f"evdetail.{key}|Открыть в штабе"],
            )
        if not e.get("mid"):
            return await reply(
                i, f"Сбор №{key} ещё не доставлен. Статус доступен в архиве."
            )
        return await reply(
            i,
            f"Сбор №{key} опубликован в «сборы». "
            + ("Обязательный." if e["must"] else "Без штрафов."),
            [f"evdetail.{key}|Открыть в штабе"],
        )
    if k in ("extend", "recall"):
        e = s["events"][args[0]]
        check(
            not e["closed"] and e["type"] == "Антирейд",
            "Тревога уже завершена или выбран обычный сбор. Откройте активный антирейд.",
        )
        if k == "extend":
            e["end"] += 900
            await send_event(g, args[0])
        else:
            check(
                t - e.get("recall", 0) >= 300,
                f"Повторный вызов станет доступен <t:{e.get('recall', 0) + 300}:R>.",
            )
            ids = [
                v
                for v in e["invited"]
                if v not in e["votes"] and v not in e["free"] and v in db.online
            ]
            check(ids, "Все уже ответили")
            e["recall"] = t
            for n in range(0, len(ids), 70):
                await dispatch.send(
                    chan(g, "сборы").send,
                    "Повторный вызов • "
                    + " ".join("<@" + v + ">" for v in ids[n : n + 70]),
                    allowed_mentions=d.AllowedMentions(
                        users=True, roles=False, everyone=False
                    ),
                )
        return await reply(
            i,
            "Тревога продлена на 15 минут."
            if k == "extend"
            else "Напоминание отправлено тем, кто не ответил.",
        )
    if k in ("stop", "cancel") and args:
        e = s["events"][args[0]]
        check(not e["closed"], "Уже завершено")
        check(
            k == "cancel" or t >= e["start"],
            "До старта можно только отменить сбор. Итоги не изменены.",
        )
        key = args[0]
        if e["type"] == "Антирейд":
            e["outcome"] = (
                "Ложная тревога"
                if k == "cancel"
                else ["База защищена", "База потеряна", "Противник отступил"][
                    int(args[1]) if len(args) > 1 else 0
                ]
            )
        else:
            e["outcome"] = "Отменён" if k == "cancel" else "Завершён штабом"
        e.update(closer=i.user.display_name, closer_id=u)
        db.finish(key, t, k == "cancel")
        db.save()
        await events76.cleanup(B, g, key, e)
        return await reply(
            i,
            f"Сбор №{key} · "
            + e["outcome"]
            + ". Итог сохранён."
            + (" Удаление объявления будет повторено." if e.get("purge") else ""),
            [f"evdetail.{key}|Итоги"],
        )
    elif k in ("mark", "exempt"):
        e = s["events"].get(x[0])
        check(
            e and not e["closed"] and not e["cancel"] and t < e["end"],
            "Сбор завершён или удалён. Выберите другой сбор.",
        )
        if k == "mark":
            check(t >= e["start"], "Сбор ещё не начался. Откройте панель после начала.")
        ids = list(dict.fromkeys(x[1].split(",")))
        check(
            1 <= len(ids) <= 25 and all(v in e["invited"] for v in ids),
            "Состав сбора изменился. Откройте список и выберите участников заново.",
        )
        rows = [f"**Сбор №{x[0]}**"]
        for v in ids:
            member = g.get_member(int(v))
            if not member or member.bot:
                rows.append(f"<@{v}> — недоступен, пропущен")
                continue
            if k == "mark":
                if events76.marked(e, v):
                    rows.append(f"<@{v}> — явка уже зачтена")
                    continue
                e.setdefault("manual", {})[v] = dict(actor=u, at=t)
                e.setdefault("history", []).append(
                    dict(user=v, at=t, actor=u, manual=True, previous=e["votes"].get(v))
                )
                e["votes"][v] = 0
                rows.append(f"<@{v}> — явка подтверждена")
            elif v in e["free"]:
                rows.append(f"<@{v}> — уже освобождён")
            else:
                e["free"].append(v)
                e.setdefault("history", []).append(
                    dict(user=v, at=t, actor=u, exempt=True)
                )
                rows.append(f"<@{v}> — освобождён от штрафов")
        db.save()
        return await reply(i, "\n".join(rows), [f"{k}|Выбрать сбор"])
    elif k == "adjust":
        check(admin(i.user) and x[0] in db.online)
        if hasattr(i, "extras"):
            i.extras["delta"] = (
                f"{nick(g, x[0])} · {x[0]}\nБаланс  {db.user(x[0])['bp']} → {db.user(x[0])['bp'] + int(x[1])} BP"
            )
        db.pay(x[0], x[2][:100], int(x[1]))
    elif k == "rates":
        check(admin(i.user))
        a, b, c = map(int, x)
        check(
            0 <= a <= 100 and 1 <= b <= 24 and 2 <= c <= 10,
            "Укажите 0–100 BP, от 1 до 24 часов и от 2 до 10 участников.",
        )
        if hasattr(i, "extras"):
            i.extras["delta"] = (
                f"BP за 10 мин • лимит часов • минимум участников\nБыло  {s['voice']}\nСтало  {[a, b, c]}"
            )
        s["beforeRate9"] = [s["voice"][:], [a, b, c]]
        s["voice"] = [a, b, c]
    elif k == "refresh":
        for p0 in s["panels"].values():
            p0["sig"] = ""
    else:
        raise ValueError("Недоступно")
    db.save()

    await reply(
        i,
        {
            "refresh": "Панели обновятся в следующем цикле.",
            "rates": "Тарифы голосовой активности сохранены.",
            "adjust": "Изменение BP записано.",
            "mark": "Явка подтверждена вручную.",
            "exempt": "Участник освобождён от штрафов за этот сбор.",
        }.get(k, "Изменения сохранены."),
    )


def eligible(g):
    return {s["channels"].get(k) for k in ("База", "Рейд", "Музыка")} | {
        int(x) for x, z in s["rooms"].items() if not z.get("guest")
    }


def activeids(c, t):
    return {
        str(m.id)
        for m in c.members
        if str(m.id) in db.online and voiceok(m) and db.user(str(m.id))["leave"] <= t
    }


last = 0
busy = False
creating = set()


def account(g):
    global last
    t = int(time.time())
    dt = t - last
    last = t
    roster(g)
    db.rollover(t)
    if dt <= 0 or dt > 20:
        if dt > 20:
            for e in s["events"].values():
                if not e["closed"] and e["start"] <= t:
                    e["gap"] = True
        return
    if running04("progress"):
        counted = eligible(g)
        for c in g.voice_channels:
            if c.id in counted and c != g.afk_channel:
                bunker.seen(B, c, t, dt)
                db.voice(activeids(c, t), dt, t)
    if not running04("events"):
        return
    for key, e in s["events"].items():
        if e["closed"] or e["start"] > t:
            continue
        c = chan(g, e.get("room", "Рейд"))
        if not c:
            e["gap"] = True
        else:
            for m in c.members:
                u = str(m.id)
                if (
                    e["votes"].get(u, 4) < 2
                    and u in db.online
                    and voiceok(m)
                    and db.user(u)["leave"] <= t
                ):
                    e.setdefault("arrival",{}).setdefault(u,t)
                    e["seconds"][u] = e["seconds"].get(u, 0) + max(
                        0, min(t, e["end"]) - max(t - dt, e["start"])
                    )
        if t >= e["end"]:
            db.finish(key, t, cancel=not e.get("mid"))


@tasks.loop(seconds=5)
async def tick():
    g = bot.get_guild(s["guild"])
    if (
        not g
        or getattr(g, "unavailable", False)
        or not bot.is_ready()
        or not s.get("ready")
    ):
        return
    try:
        if busy:
            return
        if running04("progress") or running04("events"):
            account(g)
        db.save()
        task_errors.pop("Учёт",None)
    except Exception:
        task_errors["Учёт"]=int(time.time())
        logging.exception("Учёт")


async def guard(fn, *args, task_key=None):
    name = getattr(fn,"__module__","task").split(".")[-1]+"."+getattr(fn,"__name__",type(fn).__name__)
    if task_key is not None:
        name += " · " + str(task_key)
    try:
        await fn(*args)
        task_errors.pop(name,None)
    except Exception:
        task_errors[name]=int(time.time())
        logging.exception("Панель %s", fn.__name__)
        g = bot.get_guild(s["guild"])
        if g:
            await health8.alert(
                B,
                g,
                fn.__name__,
                "Сбой фоновой операции.",
                "Проверьте канал и права бота через /diag.",
            )


async def maintain(c, r, t):
    async with access8.gate("transfer",0):
        if s["rooms"].get(str(c.id)) is r:
            await maintain_room(c,r,t)


async def maintain_room(c,r,t):
    people = [
        str(m.id)
        for m in c.members
        if str(m.id) in db.online or (r.get("guest") and guests.guest(s, m))
    ]
    if r["owner"] in creating:
        return
    if not c.voice_states and not c.members:
        if (
            t - r.setdefault("empty", t) >= (10 if r.get("guest") else 30)
            and not c.voice_states
            and bot.is_ready()
        ):
            await c.delete(reason="Bunker74:room")
            if str(c.id) in s["rooms"]:
                live74.room(B, c, "Закрыта")
            s["rooms"].pop(str(c.id), None)
        return
    r.pop("empty", None)
    owners = {z["owner"] for z in s["rooms"].values() if z is not r
              and bool(z.get("guest")) == bool(r.get("guest"))}
    people = [p for p in people if p not in owners and p not in r.get("blocked",())]
    if people and int(r["owner"]) not in c.voice_states:
        await apply_room(c,r,{"owner":people[0]})
    await roomview(c, r)


async def announce_level(g, c, q):
    await publish(
        c,
        "level" + q["id"],
        levelcard(g, q),
        [],
        f"<@{q['u']}> • {q['n'] - 1} → {q['n']} • BP #{q['rank']} • XP #{q['xp']}",
        ping=q["u"],
    )
    if not q.get("personal_sent") and mail.enabled(s, q["u"], "level"):
        await mail.level(g, g.get_member(int(q["u"])), levelcard(g, q))
        q["personal_sent"] = True
        db.save()


async def demo(g):
    console = chan(g, "консоль")
    if console and s.get("demo_sent") != console.id:
        await publish(
            console,
            "demo" + str(console.id),
            (
                5,
                "УРОВЕНЬ ПОВЫШЕН",
                [
                    "ALEX   •   ДЕМОНСТРАЦИЯ",
                    "Уровень 24 → 25",
                    "Ветеран",
                    "Приз   +625 скрапа",
                    "Топ вайпа BP   #4",
                    "Топ опыта XP   #2",
                ],
                25,
            ),
            [],
            "Пример карточки • награды и рейтинг не изменены",
        )
        s["demo_sent"] = console.id
        db.save()


@tasks.loop(seconds=10)
async def update():
    global last_sync
    g = bot.get_guild(s["guild"])
    if (
        not g
        or getattr(g, "unavailable", False)
        or busy
        or not bot.is_ready()
        or not s.get("ready")
    ):
        return
    try:
        t = int(time.time())
        roster(g)
        if running04("progress"): await guard(demo, g)
        if not s.get('safe_install') and not s.get("support_applied") and t >= s.get("support_retry_at", 0):
            s["support_retry_at"] = t + 120
            if running04("tickets"): await guard(support.migrate, B, g)
        if s.get("backup") != day(t):
            try:
                db.backup(
                    folder / ("backup-" + str(datetime.now(MSK).weekday()) + ".db")
                )
                s["backup"] = day(t)
            except Exception:
                logging.exception("Резервная копия")
        if running04("events") and s.get("calendar"):
            plus.schedule(B,t,g)
        for key, e in list(s["events"].items()) if running04("events") else ():
            if e.get("purge"):
                await guard(events76.cleanup, B, g, key, e)
            elif not e["closed"]:
                await guard(send_event, g, key)
                await guard(events76.reserve, B, g, e, key)
        if running04("clan") or running04("tickets"): await guard(answers76.retry, B, g)
        for q in list(s["queue"][:5]) if running04("progress") else (): 
            if t < q.get("retry", 0):
                continue
            c = chan(g, "консоль")
            if not c:
                break
            try:
                await announce_level(g, c, q)
                s["queue"].remove(q)
            except Exception:
                logging.exception("Сообщение уровня")
                q["retry"] = t + 120
                s["queue"].remove(q)
                s["queue"].append(q)
            db.save()
        for cid, r in list(s["rooms"].items()):
            c = g.get_channel(int(cid))
            if c:
                await guard(maintain, c, r, t)
            else:
                s["rooms"].pop(cid, None)
        for key in _panel_keys:
            if not panel_enabled(key):await guard(deactivate_panel,g,key)
        for name, card, b in panels(g):
            await guard(publish, chan(g, name), name, card, b, task_key=name)
        if running04("events"): await guard(events76.report, B, g)
        db.save()
        last_sync=int(time.time())
        task_errors.pop("Обновление",None)
    except Exception:
        task_errors["Обновление"]=int(time.time())
        logging.exception("Обновление")


@tasks.loop(seconds=5)
async def arena_loop():
    g = bot.get_guild(s["guild"])
    if (
        g
        and not getattr(g, "unavailable", False)
        and bot.is_ready()
        and not busy
        and s.get("ready")
    ):
        roster(g)
        if s.get("cup") or s.get("cup_awards"):
            await guard(cup_control.service,B,g)


@tasks.loop(seconds=5)
async def services74():
    g = bot.get_guild(s["guild"])
    if (
        g
        and not getattr(g, "unavailable", False)
        and bot.is_ready()
        and not busy
        and s.get("ready")
    ):
        await asyncio.gather(
            guard(support.tick, B, g) if running04("tickets") or support.has_pending(s) else asyncio.sleep(0),
            guard(mod74.tick, B, g) if running04("moderation") or any(
                z.get("active") and z.get("end") for z in s.get("discipline",{}).values()
            ) else asyncio.sleep(0),
            guard(core74.tick, B, g) if running04("core") else asyncio.sleep(0),
            guard(live74.flush, B, g),
            guard(live74.operations, B, g),
        )


@tasks.loop(seconds=60)
async def supervision():
    g = bot.get_guild(s["guild"])
    if g and bot.is_ready() and not busy and not g.unavailable:
        try:
            import bunker_setup
            await bunker_setup.bootstrap(B,g)
            await bunker_setup.finish(B,g)
            access8.refresh(B,g)
            await sync_access(B,g)
            if not bunker.maintenance(s):
                import bunker_releases
                await bunker_releases.publish(B, g)
            await bunker.watch(B, g)
            await guard(plus.pulse,B,g)
            await health8.watch(B, g)
        except Exception:
            logging.exception("Самопроверка")
            await health8.alert(
                B,
                g,
                "Самопроверка",
                "Не удалось завершить проверку или копирование.",
                "Проверьте доступ к data и закрытому каналу безопасности.",
            )


def register():
    @tree.command(name="codes", description="Сейф • управление кодами клана для Лидера")
    async def codes(i: d.Interaction):
        await handle(i, "vault9.menu")

    @tree.command(name="support", description="Открыть поддержку и свои обращения")
    async def support_menu(i: d.Interaction):
        await handle(i, "support")

    @tree.command(
        name="notifications", description="Мои уведомления и напоминания в ЛС"
    )
    async def dm_preferences(i: d.Interaction):
        await handle(i, "notifications")

    plus.register(B)
    community.register(B)
    bunker.register(B)
    steam_login.register(B)
    console8.register(B)
    mod74.register(B)
    music.register(
        tree,
        lambda i: (
            i.guild
            and i.guild.id == s["guild"]
            and has(s, i.user, base)
            and i.user.voice
            and i.user.voice.channel == chan(i.guild, "Музыка")
        ),
    )

    @bot.event
    async def on_ready():
        global last
        bunker.start(B)
        await steam_login.start(B)
        print("БУНКЕР в сети:", bot.user, " /setup")
        from bunker_installation import INVITE_PERMISSIONS
        print(
            d.utils.oauth_url(
                bot.user.id, permissions=d.Permissions(INVITE_PERMISSIONS)
            )
        )
        for g in bot.guilds:
            await sync(g)
            access8.refresh(B,g)
            from .verify import missing

            if missing():
                await health8.alert(
                    B,
                    g,
                    "Оформление",
                    ", ".join(missing()),
                    "Восстановите файлы из основной сборки. Текстовые панели остаются доступны.",
                )
            if access8.binding(s, g):
                await health8.alert(
                    B,
                    g,
                    "Подключение",
                    access8.binding(s, g),
                    "Сверьте папку data, выполните /diag. Не запускайте сброс.",
                )
        for e in s["events"].values():
            if not e["closed"] and (e["start"] < time.time() or not e.get("posted")):
                e["gap"] = True
        last = int(time.time())
        g = bot.get_guild(s["guild"])
        if g and s.get("apply74") and not busy:
            await install74.resume(B, g)
        if g and s.get("ready"):
            await guard(journal.access, g)
            await guard(mail.trial_access, B, g)
            if running04("tickets"): await guard(support.migrate, B, g)
            if not journal.worker.is_running():
                journal.emit("actions", "БУНКЕР в сети", "Журнал запущен")
        if not journal.worker.is_running():
            journal.worker.start()
        if not supervision.is_running():
            supervision.start()
        if not services74.is_running():
            services74.start()
        if not arena_loop.is_running():
            arena_loop.start()
        if not tick.is_running():
            tick.start()
        if not update.is_running():
            update.start()

    async def sync(g):
        tree.copy_global_to(guild=g)
        try:
            await tree.sync(guild=g)
        except d.HTTPException:
            logging.exception("Команды")

    @bot.event
    async def on_guild_join(g):
        await sync(g)

    @bot.event
    async def on_error(event, *args, **kwargs):
        logging.exception("Событие %s", event)
        g = bot.get_guild(s["guild"])
        if g:
            await health8.alert(
                B,
                g,
                event,
                "Обработка события прервана.",
                "Выполните /diag и проверьте локальный журнал.",
            )

    @tree.command(
        name="setup", description="Безопасный мастер установки BUNKER"
    )
    async def install(i: d.Interaction):
        await handle(i, "setup")

    @tree.command(
        name="reinstall", description="Пересобрать структуру BUNKER без удаления переписки"
    )
    async def reinstall(i: d.Interaction):
        await handle(i, "setup.fresh")

    @tree.command(name="ai", description="Персональный чат CORE")
    async def ai(i: d.Interaction):
        await handle(i, "ai")

    @tree.command(name="logcheck", description="Проверка прав, журнала и приветствий")
    async def logcheck(i: d.Interaction):
        await handle(i, "journal.check")

    @bot.event
    async def on_member_join(m):
        uid=str(m.id)
        if m.guild.id==s.get("guild") and uid in s.get("cup_honours",{}):
            s.setdefault("cup_awards",{}).setdefault(uid,s["cup_honours"][uid])
            s.pop("cup_award_retry",None)
            db.save()
        if access8.enabled(s, "welcome"):
            await journal.member(m.guild, m)

    @bot.event
    async def on_raw_member_remove(payload):
        if payload.guild_id==s.get("guild"):
            await plus.depart(B,bot.get_guild(payload.guild_id),payload.user.id)
        if access8.enabled(s, "welcome"):
            await journal.member(bot.get_guild(payload.guild_id), payload.user, True)

    @bot.event
    async def on_audit_log_entry_create(entry):
        if not busy and entry.guild.id == s["guild"]:
            await bunker.security(B, entry)
            if await mod74.audit(B, entry):
                return
        if not busy:
            journal.audit(entry)

    @bot.event
    async def on_member_update(before, after):
        if after.guild.id == s.get("guild") and before.roles != after.roles and not after.bot:
            if has(s, after, base):
                db.online.add(str(after.id))
            else:
                db.online.discard(str(after.id))
        if busy or not journal.ours(after.guild.id) or after.bot:
            return
        if before.roles != after.roles:
            for z in support.tickets(B).values():
                if z["state"] < 7 and (
                    support.allowed(B, before, z) != support.allowed(B, after, z)
                ):
                    z["dirty"] = True
        if s.get("guest73") and before.roles != after.roles:
            if guests.guest(s, after) and not has(s, after, base):
                if str(after.id) in s.get("guestban", []) or any(
                    not guests.exempt(s, c) and c.permissions_for(after).view_channel
                    for c in after.guild.channels
                ):
                    await after.remove_roles(
                        after.guild.get_role(s["roles"]["Гость"]),
                        reason="Конфликт гостевого доступа",
                    )
                    journal.emit(
                        "roles", "Гостевой доступ приостановлен", person_label(after)
                    )
            if (
                guests.guest(s, before)
                and not guests.guest(s, after)
                and not has(s, after, base)
            ):
                await guests.cleanup(s, after)
        if has(s, before, base) and not has(s, after, base):
            z = s.get("ai", {}).get(str(after.id))
            if z and (c := after.guild.get_channel(z["id"])):
                await c.set_permissions(after, overwrite=None, reason="Bunker74:ai")
        if before.nick != after.nick:
            journal.emit(
                "members", "Смена ника", person_label(before), person_label(after)
            )
        if not after.guild.me.guild_permissions.view_audit_log:
            for a, b, name in (
                (before, after, "Роль выдана"),
                (after, before, "Роль снята"),
            ):
                for r in b.roles:
                    if r not in a.roles:
                        journal.emit(
                            "roles",
                            name,
                            person_label(after),
                            r.name,
                            "Исполнитель неизвестен",
                        )

    @bot.event
    async def on_raw_message_edit(payload):
        if "content" in payload.data and not payload.message.author.bot:
            journal.changed(
                payload.guild_id,
                payload.channel_id,
                payload.message_id,
                payload.cached_message,
                payload.data["content"],
            )

    @bot.event
    async def on_raw_bulk_message_delete(payload):
        if not journal.allowed_chat(payload.guild_id, payload.channel_id):
            return
        cached = {m.id: m for m in payload.cached_messages}
        for mid in sorted(payload.message_ids):
            journal.changed(payload.guild_id, payload.channel_id, mid, cached.get(mid))

    @tree.error
    async def command_error(i, exc):
        await answers76.error(
            B, i, getattr(i.command, "name", "command"), getattr(exc, "original", exc)
        )

    @tree.command(
        name="status", description="Заявка, роли, обращения и ответы на сборы"
    )
    async def status(i: d.Interaction):
        await handle(i, "mystatus")

    @tree.command(name="profile", description="Моя активность")
    async def profile(i: d.Interaction):
        await handle(i, "me")

    @bot.event
    async def on_interaction(i):
        if i.type == d.InteractionType.modal_submit:
            cid = i.data.get("custom_id", "")
            if cid.startswith("b8form:"):
                vals = [
                    field.get("value", "").strip()
                    for row in i.data.get("components", [])
                    for field in row.get("components", [row.get("component", {})])
                ]
                return await handle(i, cid[7:], vals)
        if i.type == d.InteractionType.component and i.message.author == bot.user:
            key = i.data.get("custom_id", "")
            if key.startswith("b7:release:"):
                import bunker_releases
                return await bunker_releases.interact(B, i, key)
            if key.startswith("b7:hq05."):
                group = HQ_GROUPS.get(key.split(".", 1)[1])
                values = i.data.get("values", [])
                if not group or len(values) != 1 or values[0] not in group[1]:
                    return await i.response.send_message("Обновите панель Штаба.", ephemeral=True)
                return await handle(i, values[0])
            if key == "b7:mdfile" and i.data.get("values"):
                key += "." + i.data["values"][0]
            if key.startswith("b7:"):
                await handle(i, key[3:])

    @bot.event
    async def on_message(m):
        try:
            if m.guild and m.guild.id == s["guild"] and not m.author.bot:
                if busy:
                    return
                if access8.enabled(s, "core") and await core74.message(B, m):
                    return
                if running04("moderation") and await mod74.filter_message(B, m):
                    return
            journal.remember(m)
            if running04("guests"): await guests.moderate(s, m)
        except Exception:
            logging.exception("Кэш журнала")
        if (
            not m.guild
            or m.guild.id != s["guild"]
            or not running04("progress")
            or m.channel != chan(m.guild, "общение")
            or not has(s, m.author, base)
        ):
            return
        t = int(time.time())
        u = str(m.author.id)
        p = db.user(u)
        a = daily(p, t)
        text = "".join(m.content.lower().split())
        xp = s.get("web_xp", {})
        if (
            len(text) > 300
            or len(set(text)) < 5
            or text in p.get("recent", [])
            or t - p["last"] < xp.get("cooldown", 60)
            or a["msg"] >= xp.get("daily", 50)
            or p["leave"] > t
        ):
            return
        p["recent"] = ([text[:300]] + p.get("recent", []))[:10]
        p["last"] = t
        a["msg"] += 1
        db.pay(u, "Сообщение", 0, xp.get("message", 3))
        db.award(u, t)
        db.save()

    @bot.event
    async def on_guild_role_delete(role):
        if role.guild.id == s["guild"] and role.id in access8.all_ids(s,set(s["roles"])|set(s.get("role_links",{}))):
            access8.refresh(B, role.guild, role.id)
            await health8.alert(
                B,
                role.guild,
                "Роль удалена",
                role.name,
                "Откройте /settings → Роли. Назначьте замену по ID.",
            )

    @bot.event
    async def on_guild_channel_create(c):
        if c.guild.id == s["guild"] and not busy:
            await guests.isolate(s, c)

    @bot.event
    async def on_guild_channel_update(before, after):
        if after.guild.id == s["guild"] and not busy:
            await guests.isolate(s, after)

    @bot.event
    async def on_guild_channel_delete(c):
        if busy or c.guild.id != s["guild"]:
            return
        for k, v in s["channels"].items():
            if v == c.id:
                s["panels"].pop(k, None)
                await health8.alert(
                    B,
                    c.guild,
                    "Канал удалён",
                    k,
                    "Откройте /settings → Каналы и укажите замену.",
                )
        if str(c.id) in s["rooms"]:
            live74.room(B, c, "Закрыта")
        s["rooms"].pop(str(c.id), None)
        db.save()

    @bot.event
    async def on_raw_message_delete(payload):
        journal.changed(
            payload.guild_id,
            payload.channel_id,
            payload.message_id,
            payload.cached_message,
        )
        if payload.guild_id != s["guild"]:
            return
        for z in support.tickets(B).values():
            if (
                z.get("channel") == payload.channel_id
                and z["state"] < 7
                and payload.message_id in (z.get("mid"), z.get("panel"))
            ):
                z["dirty"] = True
        cup = s.get("cup")
        if (
            cup
            and cup.get("mid") == payload.message_id
            and cup["phase"] in ("open", "live")
        ):
            cup.update(mid=0, stamp=None)
            db.save()
        for k, p in list(s["panels"].items()):
            if p["id"] == payload.message_id and not k.startswith("level"):
                s["panels"].pop(k, None)

    @bot.event
    async def on_voice_state_update(m, b, a):
        await bunker.voice(B, m, b, a)
        await voice_entry(m, b, a)


async def voice_entry(m, b, a):
    g = m.guild
    entering = (
        a.channel
        and a.channel != b.channel
        and (
            (not s.get('safe_install') and a.channel.name == "Создать")
            or a.channel in (chan(g, "Создать"), chan(g, guests.VOICE))
        )
    )
    if entering:
        problem = access8.binding(s, g)
        if not problem and (
            not running04("guests" if a.channel == chan(g, guests.VOICE) else "voice")
        ):
            problem = "Создание комнат отключено. Обратитесь к Лидеру."
        if not problem and busy:
            problem = "Идёт обслуживание. Войдите повторно после завершения."
        if not problem and a.channel not in (chan(g, "Создать"), chan(g, guests.VOICE)):
            problem = (
                "Вход «Создать» не привязан. Попросите Лидера проверить /settings."
            )
        if bunker.maintenance(s) and not admin(m):
            problem = "Технические работы. Повторите позже."
        if access8.trial(s, m) and a.channel == chan(g, "Создать"):
            problem = "Для Трайала доступны голосовые комнаты в гостевой зоне."
        if problem:
            return await voice_feedback(m, problem)
        zone = a.channel == chan(g, guests.VOICE)
        if not has(s, m, base + (["Гость"] if zone else [])):
            return await voice_feedback(
                m, "Не хватает роли для этого входа. Проверьте /status.", False
            )
        if not g.get_channel(s["cats"].get(guests.ZONE if zone else "ПРИВАТЫ", 0)):
            return await voice_feedback(
                m, "Категория не найдена. Лидеру нужно сверить категории в /settings."
            )
    try:
        await voice_work(m, b, a)
    except Exception as exc:
        logging.exception("Голосовая комната")
        room = next(
            (
                g.get_channel(int(cid))
                for cid, z in s["rooms"].items()
                if z["owner"] == str(m.id) and g.id == s["guild"]
            ),
            None,
        )
        why = (
            "Комната создана "
            + room.mention
            + ". Проверьте перемещение и отправку панели."
            if room
            else "Операция с комнатой не завершена. Проверьте категорию, права управления каналами, ролями и перемещения."
        )
        await voice_feedback(m, why)


async def voice_feedback(m, text, notify=True):
    try:
        await m.send(embed=health8.embed("Голосовые комнаты", text, "warn"))
    except d.HTTPException:
        logging.warning("ЛС не доставлено", exc_info=True)
    if notify:
        await health8.alert(
            B,
            m.guild,
            "Приватный канал",
            text,
            "Откройте /diag → голосовые каналы и категории.",
        )


async def voice_work(m, b, a):
    if busy:
        return
    if m.guild.id == s["guild"]:
        live74.voice(B, m, b, a)
    g = m.guild
    u = str(m.id)
    if g.id == s["guild"] and a.channel != b.channel:
        if a.channel and str(a.channel.id) in s["rooms"]:
            s["rooms"][str(a.channel.id)].pop("empty", None)
        if b.channel and str(b.channel.id) in s["rooms"] and not b.channel.voice_states:
            s["rooms"][str(b.channel.id)]["empty"] = int(time.time())
    if (
        g.id != s["guild"]
        or not a.channel
        or a.channel == b.channel
        or not (
            (a.channel == chan(g, "Создать") and has(s, m, base))
            or (a.channel == chan(g, guests.VOICE) and has(s, m, base + ["Гость"]))
        )
        or u in creating
    ):
        return
    zone = a.channel == chan(g, guests.VOICE)
    if not running04("guests" if zone else "voice") or zone and not s.get('guest73'):
        return
    if zone and s.get("lock74"):
        await voice_feedback(
            m,
            "Гостевой вход временно закрыт штабом. Повторите после снятия ограничений.",
            False,
        )
        return await m.move_to(None)
    creating.add(u)
    try:
        for cid, r in s["rooms"].items():
            if (
                bool(r.get("guest")) == zone
                and r["owner"] == u
                and g.get_channel(int(cid))
            ):
                return await m.move_to(g.get_channel(int(cid)), reason="Bunker74:room")
        if zone:
            times = s.setdefault("guest_created", {})
            if time.time() - times.get(u, 0) < 30:
                await m.move_to(None)
                return await voice_feedback(
                    m,
                    "Пауза 30 секунд после последнего создания. Подождите и войдите снова.",
                    False,
                )
        r = dict(
            guest=zone,
            owner=u,
            allowed=[],
            blocked=[],
            locked=False,
            hidden=False,
            talk=True,
            video=True,
        )
        room = {} if zone else s.get("web_rooms", {})
        r.update(locked=room.get("locked",False), video=room.get("video",True))
        options = {}
        if room:
            options.update(user_limit=room["limit"], bitrate=min(room["bitrate"]*1000,int(g.bitrate_limit)))
        c = await g.create_voice_channel(
            room.get("name","Комната {user}").replace("{user}",m.display_name)[:100],
            **options,
            category=g.get_channel(s["cats"][guests.ZONE if zone else "ПРИВАТЫ"]),
            reason="Bunker74:room",
            overwrites=await roomrights(a.channel, r),
        )
        if zone:
            times[u] = time.time()
        s["rooms"][str(c.id)] = r
        live74.room(B, c, "Создана", m.display_name)
        db.save()
        if m.voice and m.voice.channel == a.channel:
            await m.move_to(c, reason="Bunker74:room")
        await roomview(c, r)
    finally:
        creating.discard(u)
