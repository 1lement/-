import render_budget
from bunker_roles import union as bound_roles
import copy
import asyncio, time, io, random, math, hashlib, logging
from datetime import datetime
import discord as d
from PIL import Image, ImageDraw
from ..cogs.art import write, render, DESIGN_VERSION
from ..core.layout import base, rights, channel_name
from ..core.engine import MSK

FIELDS = [
    "Название турнира 1×1",
    "Старт МСК · ДД.ММ.ГГГГ ЧЧ:ММ",
    "Количество мест · 2–16",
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
        require(len(p) < c["size"], "Свободных мест нет.")
        p[u] = " ".join(name.split())[:32] or u
    else:
        require(u in p, "Вы не записаны.")
        del p[u]
    c["last"][u] = now


def start(c, eligible):
    require(c["phase"] == "open")
    ids = [u for u in c["players"] if u in eligible]
    if len(ids) < 2:
        c["phase"] = "short"
        return
    random.SystemRandom().shuffle(ids)
    size = 1 << (len(ids) - 1).bit_length()
    pairs = [[u, None] for u in ids[: size // 2]]
    for j, u in enumerate(ids[size // 2 :]):
        pairs[j][1] = u
    random.SystemRandom().shuffle(pairs)
    c["rounds"] = [sum(pairs, [])]
    while size > 1:
        size //= 2
        c["rounds"].append([None] * size)
    for j, (u, v) in enumerate(pairs):
        if not v:
            c["rounds"][1][j] = u
    c.update(phase="live", mid=0, clean=False)


def matches(c):
    r = c["rounds"]
    for a, row in enumerate(r[:-1]):
        for j in range(len(row) // 2):
            pair = row[2 * j : 2 * j + 2]
            if all(pair) and not r[a + 1][j]:
                yield a, j, pair


def win(c, a, j, u, actor):
    require(
        c["phase"] == "live"
        and any(a == x and j == y and u in p for x, y, p in matches(c))
    )
    c["rounds"][a + 1][j] = u
    c.setdefault("history", []).append([a, j, u, actor, int(time.time())])
    if c["rounds"][-1][0]:
        c["phase"] = "done"


def label(c, u):
    if not u:
        return "—"
    return f"{list(c['players']).index(u) + 1:02} {c['players'][u]}"


def bracket(c):
    r = c["rounds"]
    w = 1120
    h = max(420, 148 + len(r[0]) * 42)
    gold = "#ffbc63"
    mint = "#67e7bc"
    im = Image.new("RGB", (w, h), "#0c161b")
    d0 = ImageDraw.Draw(im)
    for x in range(0, w, 32):
        d0.line((x, 0, x, h), "#132127")
    for y in range(0, h, 32):
        d0.line((0, y, w, y), "#132127")
    write(d0, 28, 21, "///   БУНКЕР     /     ARENA    #" + c["id"], 17, gold, 460)
    write(d0, 26, 54, c["name"], 34, "#f8f2e7", 720)
    write(d0, 805, 49, "ФИНАЛ ЗАВЕРШЁН" if r[-1][0] else "НА ВЫБЫВАНИЕ", 22, mint, 285)
    step = (w - 48) // len(r)
    bw = step - 34

    def y(i, j):
        return int(134 + (j + 0.5) * (h - 152) / len(r[i]))

    for i, row in enumerate(r):
        x = 27 + i * step
        write(
            d0,
            x,
            104,
            {
                16: "1/8 ФИНАЛА",
                8: "ЧЕТВЕРТЬФИНАЛ",
                4: "ПОЛУФИНАЛ",
                2: "ФИНАЛ",
                1: "ЧЕМПИОН",
            }[len(row)],
            15,
            gold,
            bw,
        )
        for j, u in enumerate(row):
            yy = y(i, j)
            champ = len(row) == 1
            advanced = bool(u and (champ or r[i + 1][j // 2] == u))
            col = gold if champ else mint if advanced else "#d3e2e7" if u else "#66818c"
            if not champ:
                end = y(i + 1, j // 2)
                d0.line(
                    [
                        (x + bw, yy),
                        (x + bw + 17, yy),
                        (x + bw + 17, end),
                        (x + step, end),
                    ],
                    mint if advanced else "#39505b",
                    2,
                )
            d0.rounded_rectangle(
                (x, yy - 16, x + bw, yy + 16),
                6,
                "#50331a" if champ else "#183937" if advanced else "#1a2a32",
            )
            d0.rectangle((x, yy - 12, x + 3, yy + 12), col)
            write(
                d0,
                x + 10,
                yy - 8,
                label(c, u) if u else "Проход" if i == 0 else "Ожидание",
                17,
                col,
                bw - 18,
            )
    frames = []
    for k in range(20):
        f = im.copy()
        draw = ImageDraw.Draw(f)
        for j in range(20):
            draw.rectangle(
                (812 + j * 13, 23, 819 + j * 13, 30), gold if j == k else "#42505b"
            )
        cx = 27 + (len(r) - 1) * step + bw // 2
        cy = y(len(r) - 1, 0) + 68
        for j in range(3):
            a = 120 * j + k * 18
            draw.arc((cx - 29, cy - 29, cx + 29, cy + 29), a, a + 88, gold, 3)
        draw.polygon(
            [
                (cx - 15, cy - 9),
                (cx - 8, cy - 2),
                (cx, cy - 14),
                (cx + 8, cy - 2),
                (cx + 15, cy - 9),
                (cx + 10, cy + 9),
                (cx - 10, cy + 9),
            ],
            gold,
        )
        frames.append(f.quantize(80, method=2))
    out = io.BytesIO()
    frames[0].save(
        out, "GIF", save_all=True, append_images=frames[1:], loop=0, duration=110
    )
    return out.getvalue()


def picture(c):
    if c["rounds"]:
        return bracket(c)
    lines = [
        f"АРЕНА 1×1    •    {len(c['players'])} / {c['size']} мест",
        datetime.fromtimestamp(c["start"], MSK).strftime("%d.%m.%Y    %H:%M МСК"),
    ]
    p = [label(c, u)[:16] for u in c["players"]]
    lines.extend("    /    ".join(p[i : i + 2]) for i in range(0, len(p), 2))
    if not p:
        lines.append("Запись открыта" if c["phase"] == "open" else "Нет участников")
    return render(4, "ТУРНИР · " + c["name"], lines)


def controls(c):
    prefix = "cup." + c["id"] + "."
    opts = {
        "open": [
            "join|Участвовать",
            "leave|Отменить участие",
            "list|Состав",
            "cancel|Отменить турнир",
        ],
        "live": [
            "mine|Мой матч",
            "result|Указать победителя",
            "cancel|Отменить турнир",
        ],
    }.get(c["phase"], [])
    return [prefix + o for o in opts]


def action(c, args, u, name, staff, now):
    key, op, *rest = args
    require(c and key == c["id"])

    def btn(k, title):
        return "cup." + key + "." + k + "|" + title

    if op in ("join", "leave"):
        signup(c, u, name, op == "join", now)
        return ("Вы в составе." if op == "join" else "Запись отменена."), []
    if op == "list":
        return "\n".join(label(c, x) for x in c["players"]) or "Нет участников", []
    if op == "mine":
        for a, j, p in matches(c):
            if u in p:
                return (
                    f"Раунд {a + 1} · матч {j + 1} · соперник <@{p[1 - p.index(u)]}>",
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
    require(c["phase"] in ("open", "live"))
    if op == "cancel":
        return "Завершить без победителя?", [
            btn("abort." + c["phase"], "Подтвердить отмену")
        ]
    if op == "abort":
        require(rest == [c["phase"]])
        c["phase"] = "cancelled"
        return "Турнир отменён.", []
    require(c["phase"] == "live")
    if op == "result":
        return "Выберите матч", [
            btn(f"pair.{a}.{j}", f"{a + 1}.{j} · {label(c, p[0])} / {label(c, p[1])}")
            for a, j, p in matches(c)
        ]
    a, j = map(int, rest[:2])
    pair = next((p for x, y, p in matches(c) if (x, y) == (a, j)), None)
    require(pair)
    if op == "pair":
        return "Кто победил?", [btn(f"confirm.{a}.{j}.{v}", label(c, v)) for v in pair]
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
            ch = await g.create_text_channel(
                channel_name("турниры"), category=cat, overwrites=rights(g, s, base)
            )
            s["channels"]["турниры"] = ch.id
            db.save()
            return
        c = s.get("cup")
        if not c:
            return
        ch, problem = destination(g, s)
        if problem:
            logging.warning("Турнир %s: %s", c["id"], problem)
            return
        if c["phase"] == "open" and time.time() >= c["start"]:
            c["registration8"] = c.get("mid", 0)
            start(c, db.online)
            db.save()
        phase = c["phase"]
        stamp = hashlib.sha256(
            repr((DESIGN_VERSION,c["id"], phase, c["players"], c["rounds"], ch.id)).encode()
        ).hexdigest()
        if stamp != c.get("stamp"):
            title = d.utils.escape_markdown(c["name"])
            info = d.utils.escape_markdown(c["info"])
            head = {
                "open": "Регистрация открыта",
                "live": "Турнир начался",
                "done": "Турнир завершён",
                "short": "Недостаточно игроков",
                "cancelled": "Турнир отменён",
            }[phase]
            text = f"🏆 **{title}** · {head}\n<t:{c['start']}:F> · {info}"
            if phase == "open":
                text += f"\nПауза между изменениями — {c['delay']} сек. На старте снимается объявление регистрации."
            if phase == "done":
                text += "\nПобедитель — <@" + c["rounds"][-1][0] + ">"
            opts = controls(c)
            file = d.File(
                io.BytesIO(await render_budget.render(picture, copy.deepcopy(c))),
                filename="arena.gif",
            )
            if c["phase"] != phase:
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
                msg = await ch.send(
                    " ".join("<@&%d>" % r.id for r in roles) + "\n" + text,
                    file=file,
                    view=v,
                    allowed_mentions=mentions,
                )
                c.update(mid=msg.id, pinged=True)
            c["stamp"] = stamp
            db.save()
        if c.get("clean") is False and c["mid"] and phase in ("live", "done"):
            await ch.fetch_message(c["mid"])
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
