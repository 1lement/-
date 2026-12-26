from ..core import themes as themes
from PIL import ImageOps
from PIL import Image, ImageDraw, ImageFont, ImageSequence, ImageChops
from functools import lru_cache
from pathlib import Path
from . import industrial_motion as motion
import math, colorsys, io, random

DESIGN_VERSION = "bunker-industrial-network-v1"
ASSETS = Path(__file__).resolve().parents[1] / "assets"

@lru_cache(60)
def font(size):
    return ImageFont.truetype(str(ASSETS / "font.ttf"), size)


def write(d, x, y, s, size, col, w):
    s = str(s)
    while size > 14 and font(size).getlength(s) > w:
        size -= 1
    while len(s) > 2 and font(size).getlength(s) > w:
        s = s[:-2] + "…"
    d.text((x, y), s, font=font(size), fill=col, anchor="lt")


def render(model, head, lines, n=0, skin=None, event=None, instrument_kind=None, *, accent_override=None, media_data=None, kind_override=None):
    frames = []
    rng = random.Random(n)
    kind = kind_override or motion.kind_for(model,head,lines,instrument_kind)
    color = accent_override or motion.accent(kind)
    if n:
        color = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(n * 0.618 % 1, 0.56, 1))
    if event is not None:
        color = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(event / 65536, 0.52, 1))
    h = max(400, 135 + len(lines) * 36)
    bg = Image.new("RGB", (960, h), "#151412")
    if skin is not None:
        style, color, night = themes.palettes[skin // 9]
        bg.paste(night, (0, 0, 960, h))
    d = ImageDraw.Draw(bg)
    for i in range(0, 960, 32):
        d.line((i, 0, i, h), "#24211D")
    for i in range(0, h, 32):
        d.line((0, i, 960, i), "#24211D")
    d.rectangle((8, 25, 12, h - 20), color)
    write(
        d,
        34,
        25,
        "///   BUNKER  •  RUST CLAN BOT" + (f"   LVL {n:03}" if n else ""),
        17,
        color,
        520,
    )
    if skin is not None:
        write(d, 32, h - 23, themes.name(skin).upper(), 15, color, 515)
        d.rectangle((8, 25, 12, h - 20), color)
    write(d, 32, 61, head, 42, "#faf6e9", 528)
    for i, line in enumerate(lines):
        y = 123 + 36 * i
        if i % 2 == 0:
            d.rounded_rectangle((24, y - 6, 560, y + 25), 3, "#24211D")
        write(d, 34, y, line, 22, color if i == 0 else "#e4e9e9", 518)
    particles = [
        (rng.random() * 6.28, rng.randrange(90, 170), rng.randrange(1, 5))
        for _ in range(30)
    ]
    custom_frames=None
    if media_data:
        from bunker_panel_studio import load_media
        custom_frames=load_media(media_data)
    for j, frame in enumerate(motion.frames(kind) if not custom_frames else (custom_frames[j%len(custom_frames)] for j in range(24))):
        im = bg.copy()
        pic = frame
        if skin is not None:
            pic = ImageOps.colorize(
                pic.convert("L"), night, "#fff9e7", mid=color, midpoint=155
            )
        im.paste(pic, (588, h // 2 - 175))
        d = ImageDraw.Draw(im)
        a = j * math.tau / 24
        for k in range(24):
            d.rectangle(
                (596 + k * 14, h - 19, 604 + k * 14, h - 15),
                color if k <= j else "#36312B",
            )
        if skin is not None:
            x, y = 763, h // 2
            for m in range(3 + skin % 9):
                theta = 360 * m / (3 + skin % 9) + j * 15
                if skin // 9 == 0:
                    d.arc(
                        (x - 167, y - 167, x + 167, y + 167),
                        theta,
                        theta + 14,
                        color,
                        3,
                    )
                elif skin // 9 == 1:
                    yy = y - 168 + (j * 14 + m * 31) % 336
                    d.line((x - 170, yy, x - 155, yy), color, 2)
                    d.line((x + 154, yy, x + 170, yy), color, 2)
                elif skin // 9 == 2:
                    xx = x + 161 * math.cos(math.radians(theta))
                    yy = y + 161 * math.sin(math.radians(theta))
                    d.ellipse((xx - 4, yy - 4, xx + 4, yy + 4), color)
                else:
                    xx = x - 150 + m * 27
                    d.line(
                        (xx, y + 160, xx + 6, y + 145 - 12 * math.sin(a + m)),
                        color,
                        5,
                    )
        if n:
            for m in range(3 + n % 9):
                start = 360 * m / (3 + n % 9) + j * 15 * (1 + n % 3)
                d.arc(
                    (594, h // 2 - 169, 932, h // 2 + 169),
                    start,
                    start + 140 / (3 + n % 9),
                    color,
                    2 + n % 4,
                )
            for angle, r, w in particles:
                x = 763 + r * math.cos(angle + a)
                y = h // 2 + r * math.sin(angle + a)
                d.ellipse((x - w, y - w, x + w, y + w), color)
            d.rounded_rectangle(
                (702, h // 2 + 94, 824, h // 2 + 151), 10, "#101820", color, 2
            )
            d.text((763, h // 2 + 121), str(n), font=font(36), fill=color, anchor="mm")
        if event is not None:
            for m in range(3 + event % 7):
                phase = j * 15 * (1 + event % 3) + m * 360 / (3 + event % 7)
                d.arc(
                    (599, h // 2 - 164, 927, h // 2 + 164),
                    phase,
                    phase + 18,
                    color,
                    3,
                )
            for m in range(16):
                x = 354 + m * 12
                delta = int(2 + 8 * abs(math.sin(a + m * 0.45 + event)))
                d.line((x, 34 - delta, x, 34 + delta), color, 4)
        if instrument_kind or head == "ЦЕНТР ПОДДЕРЖКИ":
            from .support_motion import instrument

            instrument(d, instrument_kind or "centre", a, color, h // 2)
        frames.append(im.quantize(112, method=Image.Quantize.FASTOCTREE))
    out = io.BytesIO()
    frames[0].save(
        out,
        "GIF",
        save_all=True,
        append_images=frames[1:],
        loop=0,
        duration=125,
        optimize=True,
    )
    return out.getvalue()


@lru_cache(maxsize=2)
def model_frames(model):
    # Keep a compatible entry point for callers that request a numbered model.
    return motion.frames(motion.MODELS[model % len(motion.MODELS)])
