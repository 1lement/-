import render_budget
from . import cup_rules as rules
from .cup_delivery import deliver
from bunker_roles import union as bound_roles
import copy
import asyncio, time, io, random, math, hashlib, logging
from datetime import datetime
import discord as d
from ..cogs.art import render, DESIGN_VERSION
from ..core.layout import base, rights, channel_name
from ..core.engine import MSK
from .cup_bracket import VERSION as BRACKET_VERSION, render as render_bracket

FIELDS = [
    "Название турнира",
    "Старт МСК · ДД.ММ.ГГГГ ЧЧ:ММ",
    "Мест · 2–16 или 8x3 для 8 троек",
    "Пауза между ответами · 30–3600 секунд",
    "Правила или приз (до 100 знаков)",
]
gate = asyncio.Lock()


def require(cond, text="Действие устарело. Откройте актуальную сетку."):
    if not cond:
        raise ValueError(text)


def create(key, x, now):
    try:
        start = int(
            datetime.strptime(x[1], "%d.%m.%Y %H:%M").replace(tzinfo=MSK).timestamp()
        )
        size, delay = int(x[2]), int(x[3])
    except ValueError:
        raise ValueError("Проверьте числа и дату, например 24.12.2027 20:00 МСК.")
    require(start > now + 5, "Укажите время в будущем.")
    require(
        2 <= size <= 16 and 30 <= delay <= 3600,
        "Нужно 2–16 мест и пауза 30–3600 секунд.",
    )
    require(
        0 < len(x[0]) <= 40 and 0 < len(x[4]) <= 100,
        "Название до 40 знаков, правила до 100.",
    )
    return dict(
        id=key,
        name=x[0],
        start=start,
        size=size,
        delay=delay,
        info=x[4],
        phase="open",
        players={},
        last={},
        rounds=[],
        mid=0,
    )


def signup(c, u, name, join, now):
    require(c["phase"] == "open" and now < c["start"], "Запись завершена.")
    left = c["last"].get(u, 0) + c["delay"] - now
    require(
        left <= 0 or u not in c["last"],
        f"Следующее изменение через {math.ceil(left)} сек.",
    )
    p = c["players"]
    if join:
        require(u not in p, "Вы уже записаны.")
        require(len(p) < rules.capacity(c) + c.get("reserve", 0), "Свободных мест нет.")
        c.setdefault("order", list(p)).append(u)
        p[u] = " ".join(name.split())[:32] or u
    else:
        require(u in p, "Вы не записаны.")
        del p[u]
        if u in c.get("order", []):
            c["order"].remove(u)
    c["last"][u] = now


def start(c, eligible):
    require(c["phase"] == "open")
    ids = rules.draw(c, eligible)
    if len(ids) < 2:
        c["phase"] = "short"
        return
    random.SystemRandom().shuffle(ids)
    size = 1 << (len(ids) - 1).bit_length()
    match_count = size // 2
    bye_count = size - len(ids)
    bye_slots = set()
    for offset in range(bye_count):
        slot = round(offset * match_count / max(1, bye_count))
        while slot in bye_slots and slot < match_count - 1:
            slot += 1
        bye_slots.add(slot)
    pairs = []
    cursor = 0
    for j in range(match_count):
        pair = [ids[cursor], None]
        cursor += 1
        if j not in bye_slots:
            pair[1] = ids[cursor]
            cursor += 1
        pairs.append(pair)
    c["rounds"] = [sum(pairs, [])]
    while size > 1:
        size //= 2
        c["rounds"].append([None] * size)
    for j, (u, v) in enumerate(pairs):
        if not v:
            c["rounds"][1][j] = u
    c.update(phase="preparing" if c.get("managed") else "live", mid=0, clean=False)


def matches(c):
    r = c["rounds"]
    for a, row in enumerate(r[:-1]):
        for j in range(len(row) // 2):
            pair = row[2 * j : 2 * j + 2]
            if all(pair) and not r[a + 1][j]:
                yield a, j, pair
    pair = rules.bronze_pair(c)
    if pair and not c.get("bronzeWinner"):
        yield *rules.bronze_slot(c), pair


def win(c, a, j, u, actor, technical=False):
    require(
        c["phase"] == "live"
        and any(a == x and j == y and u in p for x, y, p in matches(c))
    )
    rules.record(c, a, j, u, actor, int(time.time()), technical)


def label(c, u):
    if not u:
        return "—"
    if u in c.get("teams", {}):
        return rules.names(c)[u]
    return f"{list(c['players']).index(u) + 1:02} {c['players'][u]}"


def bracket(c):
    """Render the saved bracket without changing tournament state."""
    return render_bracket(c)


def picture(c):
    return render_bracket(c)


def controls(c):
    prefix = "cup." + c["id"] + "."
    opts = {
        "open": [
            "join|Участвовать",
            "leave|Отменить участие",
            "list|Состав",
            "rules|Правила",
            "manage|Управление",
        ],
        "preparing": ["grid|Сетка", "manage|Управление"],
        "live": [
            "list|Состав",
            "mine|Мой матч",
            "grid|Сетка",
            "rules|Правила",
            "manage|Управление",
        ],
    }.get(c["phase"], [])
    if c["phase"]=="open" and 0<c["start"]-time.time()<=600:
        opts.append("ready|Я готов")
    if c["phase"]=="open" and c.get("captainTeams"):
        opts.append("team|Моя команда")
    return [prefix + o for o in opts]


def action(c, args, u, name, staff, now):
    key, op, *rest = args
    require(c and key == c["id"])

    def btn(k, title):
        return "cup." + key + "." + k + "|" + title

    if op in ("join", "leave"):
        signup(c, u, name, op == "join", now)
        if op == "join" and len(c["players"]) > rules.capacity(c):
            return "Вы в резерве. При наличии места бот включит вас в состав перед стартом.", []
        return ("Вы в составе." if op == "join" else "Запись отменена."), []
    if op == "list":
        if c.get("teams"):
            return "\n".join(label(c,k)+" · "+", ".join(c["players"][x][:17] for x in team)
                             for k,team in c["teams"].items()), []
        return "\n".join(label(c,x)[:19] for x in c.get("order",c["players"])) or "Нет участников", []
    if op == "mine":
        u = rules.entrant(c, u)
        if not u:
            return "Вы не попали в основной состав.", []
        for a, j, p in matches(c):
            if u in p:
                return (
                    f"Раунд {a + 1} · матч {j + 1} · " + label(c,u) + " / " + label(c,p[1-p.index(u)]) + rules.scoreline(c,a,j,p),
                    [],
                )
        if not c["rounds"] or u not in c["rounds"][0]:
            return "Вы не участвуете.", []
        if c["rounds"][-1][0] == u:
            return "Вы чемпион!", []
        i = max(x for x, row in enumerate(c["rounds"]) if u in row)
        return (
            "Вы выбыли."
            if c["rounds"][i + 1][c["rounds"][i].index(u) // 2]
            else "Ждём соперника."
        ), []
    require(staff, "Доступно только штабу.")
    require(c["phase"] in ("open", "preparing", "live"))
    if op == "cancel":
        return f"Отменить «{c['name']}» без победителя? Игроков: {len(c['players'])}. Временные комнаты и роль будут удалены.", [
            btn("abort." + c["phase"], "Подтвердить отмену")
        ]
    if op == "abort":
        require(rest == [c["phase"]])
        c["phase"] = "cancelled"
        return "Турнир отменён.", []
    require(c["phase"] == "live")
    if op == "result":
        return "Выберите матч", [
            btn(f"pair.{a}.{j}", f"{a + 1}.{j+1} · {label(c, p[0])} / {label(c, p[1])}"[:80])
            for a, j, p in matches(c)
        ]
    a, j = map(int, rest[:2])
    pair = next((p for x, y, p in matches(c) if (x, y) == (a, j)), None)
    require(pair)
    if op == "pair":
        return "Кто победил в игре?" + rules.scoreline(c,a,j,pair), [btn(f"confirm.{a}.{j}.{v}", label(c, v)) for v in pair]
    v = rest[2]
    require(v in pair)
    if op == "confirm":
        return "Подтвердить победу " + label(c, v) + "?", [
            btn(f"win.{a}.{j}.{v}", "Подтвердить результат")
        ]
    require(op == "win")
    win(c, a, j, v, u)
    return "Результат сохранён.", []


def destination(g, s):
    cat = g.get_channel(s["cats"].get("УВЕДОМЛЕНИЯ", 0))
    ch = g.get_channel(s["channels"].get("турниры", 0))
    if not cat:
        return None, "Категория уведомлений не найдена. Откройте /settings → Категории и выберите «УВЕДОМЛЕНИЯ»."
    if not ch or ch.type not in (d.ChannelType.text, d.ChannelType.news):
        return None, "Текстовый канал турниров не найден. В /settings → Каналы привяжите «турниры»."
    if ch.category_id != cat.id:
        return None, "Канал турниров вне категории уведомлений. Переместите его в «УВЕДОМЛЕНИЯ» или исправьте привязку в /settings."
    perms = ch.permissions_for(g.me)
    missing = [title for attr, title in (
        ("view_channel", "Просматривать канал"),
        ("send_messages", "Отправлять сообщения"),
        ("attach_files", "Прикреплять файлы"),
        ("read_message_history", "Читать историю сообщений"),
    ) if not getattr(perms, attr)]
    if missing:
        return None, "Недостаточно прав для турнира. Разрешите боту в канале «" + ch.name + "» права «" + "», «".join(missing) + "»."
    return ch, ""


async def ensure_public(g, ch):
    """Make the tournament announcement readable without changing writers."""
    overwrites = getattr(ch, "overwrites", None)
    if not isinstance(overwrites, dict) or not hasattr(ch, "edit"):
        return
    current = overwrites.get(g.default_role)
    if current and current.view_channel is True and current.read_message_history is True:
        return
    updated = dict(overwrites)
    public = copy.copy(current) if current else d.PermissionOverwrite()
    public.view_channel = True
    public.read_message_history = True
    updated[g.default_role] = public
    await ch.edit(overwrites=updated, reason="BUNKER • публичная сетка турнира")


async def sync(g, db, buttons):
    if gate.locked():
        return
    async with gate:
        s = db.s
        cat = g.get_channel(s["cats"].get("УВЕДОМЛЕНИЯ", 0))
        if not cat:
            return
        cid = s["channels"].get("турниры")
        if not cid:
            if s.get("safe_install"):
                return  # The installer owns channel creation on managed servers.
            ch = await g.create_text_channel(
                channel_name("турниры"), category=cat,
                overwrites=rights(g, s, base, public=True)
            )
            s["channels"]["турниры"] = ch.id
            db.save()
        c = s.get("cup")
        if not c:
            return
        if not cid:
            problem = ""
        else:
            ch, problem = destination(g, s)
        if problem:
            logging.warning("Турнир %s: %s", c["id"], problem)
            return
        await ensure_public(g, ch)
        if not c.get("managed") and c["phase"] == "open" and time.time() >= c["start"]:
            c["registration8"] = c.get("mid", 0)
            start(c, db.online)
            db.save()
        phase = c["phase"]
        revision = c.get("revision",0)
        checkin = phase=="open" and 0<c["start"]-time.time()<=600
        winner = c["rounds"][-1][0] if phase=="done" else None
        awarded = bool(winner and all(s.get("cup_honours",{}).get(u)==c["id"] for u in rules.champions(c)))
        stamp = hashlib.sha256(
            repr((DESIGN_VERSION,BRACKET_VERSION,c["id"],phase,c["players"],c["rounds"],ch.id,revision,
                  checkin,c.get("fault"),c.get("step"),awarded,c.get("cleaned"))).encode()
        ).hexdigest()
        if stamp != c.get("stamp"):
            title = d.utils.escape_markdown(c["name"])
            info = d.utils.escape_markdown(c["info"])
            head = {
                "open": "Регистрация открыта",
                "live": "Турнир начался",
                "preparing": "Подготовка комнат",
                "done": "Турнир завершён",
                "short": "Недостаточно игроков",
                "cancelled": "Турнир отменён",
            }[phase]
            text = f"🏆 **{title}** · {rules.format_name(c)} · {head}\n<t:{c['start']}:F> · {info}"
            if c.get("host") and phase in ("open","live"):
                mode = "командные" if c.get("teamSize",1)>1 else "личные" if c.get("mode")=="personal" else "по матчам"
                text += f"\nВедущий <@{c['host']}> · Комнаты {mode}"
            if c.get("fault"):
                text+="\n⚠ "+c["fault"][:180]
            if phase == "open":
                if c.get("teamSize",1)>1:
                    text+=f"\nДо {c['size']} команд. " + ("Капитаны собирают состав через «Моя команда»." if c.get("captainTeams") else "Автоматическое распределение.")
                if c.get("reserve"):
                    text+=f"\nДополнительных мест в резерве — {c['reserve']}."
                if c.get("checkin"):
                    text+="\nГотовность обязательна. Подтвердите её в последние 10 минут до старта."
                if any(c.get("rewards",{}).values()):
                    r=c["rewards"]
                    text+=f"\nКаждому победителю — {r['bp']} BP, {r['xp']} XP, {r['scrap']} скрапа."
                if checkin:
                    text+=f"\nНажмите «Я готов» · Подтвердили {len(c.get('ready',[]))} из {len(c['players'])}."
                text += f"\nПауза между изменениями — {c['delay']} сек. На старте снимается объявление регистрации."
            if phase == "live":
                if c.get("paused"):
                    text+="\n⏸ Пауза. Результаты временно не принимаются."
                elif c.get("managed"):
                    text+="\nОткройте «Мой матч», чтобы перейти в голосовой канал."
                text += "\nСетка, пары и счёт показаны в GIF ниже."
            if phase == "done":
                text += "\n🏆 " + label(c,winner) + " · " + " ".join(f"<@{u}>" for u in rules.champions(c))
                if c.get("bronzeWinner"):
                    text += "\n🥉 " + d.utils.escape_markdown(label(c,c["bronzeWinner"]))
                if awarded:
                    text+=" · 🏆 Победитель турнира"
                if c.get("cleanup_at") and not c.get("cleaned"):
                    text+=f"\nТурнирные каналы будут удалены <t:{c['cleanup_at']}:R>."
            opts = controls(c)
            file = d.File(
                io.BytesIO(await render_budget.render(picture, copy.deepcopy(c))),
                filename="arena.gif",
            )
            if (s.get("cup") is not c or c["phase"] != phase or c.get("revision",0)!=revision
                    or s["channels"].get("турниры") != ch.id
                    or (phase=="open" and not c.get("fault") and time.time() >= c["start"])):
                file.close()
                return
            v = buttons(*opts)
            if c["mid"]:
                try:
                    await ch.get_partial_message(c["mid"]).edit(
                        content=text,
                        view=v,
                        attachments=[file],
                        allowed_mentions=d.AllowedMentions.none(),
                    )
                except d.NotFound:
                    c["mid"] = 0
                    file.reset()
            if not c["mid"]:
                roles = (
                    [d.Object(id=rid) for rid in sorted(bound_roles(s,base))]
                    if phase == "open" and not c.get("pinged")
                    else []
                )
                mentions = d.AllowedMentions(
                    users=False, everyone=False, roles=roles, replied_user=False
                )
                slot="register" if phase=="open" else "bracket"
                recovering=f"{ch.id}/{slot}" in c.get("sending",{})
                msg = await deliver(db,c,ch,slot,
                    " ".join("<@&%d>" % r.id for r in roles) + "\n" + text,
                    file=file,
                    view=v,
                    allowed_mentions=mentions,
                )
                if phase=="open" and c["phase"]!="open":
                    c["registration8"]=msg.id
                    db.save()
                    return
                c.update(mid=msg.id, pinged=True)
                if recovering:
                    # Recovered after a restart. The stored post may predate the current revision.
                    stamp=None
            c["stamp"] = stamp
            db.save()
        if c.get("clean") is False and c["mid"] and phase in ("live", "done"):
            try:
                await ch.fetch_message(c["mid"])
            except d.NotFound:
                c.update(mid=0,stamp=None)
                db.save()
                return
            await ch.purge(
                limit=100,
                before=d.Object(id=c["mid"]),
                check=lambda m: (
                    m.id == c.get("registration8")
                    and m.id < c["mid"]
                    and not m.pinned
                    and m.type.is_deletable()
                ),
            )
            c["clean"] = True
            db.save()
