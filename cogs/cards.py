from PIL import Image, ImageDraw
from ..cogs.art import write
from ..cogs.art import motion
import math, io, hashlib, functools, re

M = "#A8A29A"
W = "#F4F1EA"
G = "#84CC16"
A = "#D6A251"
colors = dict(
    voice=G,
    edit=A,
    delete="#CD412B",
    roles=A,
    structure=A,
    members=G,
    mod="#CD412B",
    rooms=G,
    cup=A,
    money=A,
    actions=A,
)


@functools.lru_cache(3)
def model(kind):
    return tuple(f.resize((166,166), Image.Resampling.LANCZOS) for f in motion.frames(kind))


def render(n, title, date, lines, color, opening=False):
    seed = int.from_bytes(hashlib.sha256(title.encode()).digest()[:2], "big")
    h = max(244, 145 + len(lines) * 40)
    base = Image.new("RGB", (912, h), motion.BG)
    d = ImageDraw.Draw(base)
    d.rectangle((0, 0, 6, h), color)
    write(d, 29, 21, date, 19, color, 640)
    write(d, 28, 57, title, 34, W, 660)
    for i, line in enumerate(lines):
        y = 110 + i * 40
        label, sep, v = line.partition("  ")
        if sep and label.isdigit():
            write(d, 30, y, label, 20, color, 50)
            write(d, 84, y, v.strip(), 22, W, 596)
        elif sep and len(label) < 20:
            write(d, 30, y, label, 21, M, 190)
            write(d, 230, y, v, 23, color if i == 0 else W, 459)
        else:
            write(d, 30, y, line, 23, W, 655)
    d.line((29, h - 23, 673, h - 23), motion.STEEL, 2)
    frames = []
    mask = Image.new("L", (166, 166))
    ImageDraw.Draw(mask).ellipse((0, 0, 165, 165), 255)
    kind="gate" if opening else ("rules" if "ПРАВИЛА" in title.upper() else "journal")
    for j, pic in enumerate(model(kind)):
        im = base.copy()
        d = ImageDraw.Draw(im)
        x = 798
        y = h // 2
        im.paste(pic, (x - 83, y - 83), mask)
        if opening:
            w = int(79 * max(0, math.cos(min(1, j / 13) * math.pi / 2)))
            for a in [-1, 1]:
                if w:
                    xx = x + a * (80 - w)
                    d.rectangle(
                        (min(xx, x + a * 80), y - 79, max(xx, x + a * 80), y + 79),
                        motion.STEEL,
                    )
                    d.line((xx, y - 78, xx, y + 78), color, 3)
        for angle in range(0, 360, 15):
            a = angle + seed + j * 4
            d.arc(
                (x - 91, y - 91, x + 91, y + 91),
                a,
                a + 10,
                color if angle % 90 < 50 else motion.STEEL,
                3,
            )
        for k in range(16):
            v = int(3 + 8 * (1 + math.sin(j * math.pi / 6 + k * 0.9 + seed)))
            d.rectangle((x - 62 + k * 8, h - 13 - v, x - 58 + k * 8, h - 13), color)
        frames.append(im.quantize(112, method=Image.Quantize.FASTOCTREE))
    buf = io.BytesIO()
    frames[0].save(
        buf,
        "GIF",
        save_all=True,
        append_images=frames[1:],
        loop=0,
        duration=90,
        disposal=1,
    )
    return buf.getvalue()


@functools.lru_cache(2)
def gate(ok):
    """Modern guest cards. The journal renderer below intentionally stays old."""
    from .art import render as cinematic
    if ok:
        return cinematic(
            0,
            "ГОСТЕВАЯ ЗОНА",
            [
                "КПП  /  ДОСТУП ОТКРЫТ",
                "Роль  Гость",
                "Чат  Для гостей и клана",
                "Войти  Открыть свой войс",
            ],
            winter=True,
            kind_override="gate",
        )
    return cinematic(
        9,
        "ПРАВИЛА БУНКЕРА",
        [
            "КПП  /  ГОСТЕВОЙ ДОПУСК",
            "01  Без оскорблений и травли",
            "02  Без угроз и дискриминации",
            "03  Без публикации чужих данных",
            "04  Без спама и рекламы",
            "05  Соблюдайте правила Discord",
        ],
        winter=True,
        kind_override="gate",
    )


def log(n, cat, title, date, lines):
    out = []
    for line in lines:
        if not line:
            continue
        if line.startswith("Отправлено "):
            continue
        line = re.sub(r"\s*·\s*(?:ID )?\d{15,21}$", "", line)
        if len(line) > 54:
            line = line[:52] + "…"
        out.append(line)
    if len(out) > 6:
        out = out[:5] + [f"Ещё {len(out) - 5} строк   /   Подробнее"]
    return render(n, title, date, out, colors.get(cat, A))
