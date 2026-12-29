from ..core import themes as themes
from PIL import ImageOps
from PIL import Image, ImageDraw, ImageFont, ImageSequence, ImageChops, ImageFilter
from functools import lru_cache
from pathlib import Path
from . import industrial_motion as motion
import math, colorsys, io, random

DESIGN_VERSION = "bunker-cinematic-signal-v2"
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


def _poster_base(height, color):
    """Build the shared BUNKER poster surface used by Discord attachments."""
    dark = (10, 13, 18)
    steel = (25, 34, 43)
    bg = Image.new("RGB", (960, height), dark)
    d = ImageDraw.Draw(bg)
    for y in range(height):
        t = y / max(1, height - 1)
        edge = tuple(int(dark[i] * (1 - t) + steel[i] * t) for i in range(3))
        d.line((0, y, 960, y), fill=edge)
    # Soft colour bloom behind the icon gives the card a cinematic focal point
    # without compromising text contrast on the left.
    glow = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    accent = color if isinstance(color, tuple) else (214, 162, 81)
    gd.ellipse((560, height // 2 - 250, 980, height // 2 + 250), fill=(*accent, 52))
    gd.polygon(((560, 0), (680, 0), (980, height), (860, height)), fill=(*accent, 25))
    bloom = glow.filter(ImageFilter.GaussianBlur(34))
    bg.paste(bloom, (0, 0), bloom)
    d = ImageDraw.Draw(bg)
    for x in range(0, 960, 48):
        d.line((x, 0, x - 170, height), fill="#263541", width=1)
    d.line((26, 22, 934, 22), fill="#92a6b6", width=1)
    d.line((26, 24, 238, 24), fill=accent, width=3)
    return bg


def render(model, head, lines, n=0, skin=None, event=None, instrument_kind=None, profile_frame=None, *, accent_override=None, media_data=None, kind_override=None, winter=False, portrait_data=None):
    frames = []
    rng = random.Random(n)
    kind = kind_override or motion.kind_for(model,head,lines,instrument_kind)
    color = accent_override or motion.accent(kind)
    if n:
        color = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(n * 0.618 % 1, 0.56, 1))
    if event is not None:
        color = tuple(int(x * 255) for x in colorsys.hsv_to_rgb(event / 65536, 0.52, 1))
    h = max(400, 135 + len(lines) * 36)
    bg = _poster_base(h, color)
    if skin is not None:
        style, color, night = themes.palettes[skin // 9]
        bg.paste(night, (0, 0, 960, h))
    d = ImageDraw.Draw(bg)
    for i in range(0, 960, 32):
        d.line((i, 0, i, h), "#26313A")
    for i in range(0, h, 32):
        d.line((0, i, 960, i), "#202A32")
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
        # A Pro user's uploaded media remains untouched by the seasonal layer.
        winter=False
    portrait=None
    portrait_mask=None
    if portrait_data:
        try:
            with Image.open(io.BytesIO(portrait_data)) as source:
                portrait=ImageOps.fit(source.convert('RGB'),(88,88))
            portrait_mask=Image.new('L',(88,88))
            ImageDraw.Draw(portrait_mask).ellipse((0,0,87,87),255)
        except Exception:
            portrait=None
            portrait_mask=None
    for j, frame in enumerate(motion.frames(kind, winter=winter) if not custom_frames else (custom_frames[j%len(custom_frames)] for j in range(24))):
        im = bg.copy()
        pic = frame
        if skin is not None:
            pic = ImageOps.colorize(
                pic.convert("L"), night, "#fff9e7", mid=color, midpoint=155
            )
        im.paste(pic, (588, h // 2 - 175))
        d = ImageDraw.Draw(im)
        a = j * math.tau / 24
        if portrait and portrait_mask:
            px,py=836,max(26,h-112)
            im.paste(portrait,(px,py),portrait_mask)
            d=ImageDraw.Draw(im)
            d.arc((px-5,py-5,px+93,py+93),j*9,j*9+280,color,3)
        # A controlled light sweep separates the live frame from a static PNG.
        sweep = 600 + (j * 18) % 310
        d.line((sweep, h // 2 - 166, min(948, sweep + 64), h // 2 + 166), fill=color, width=2)
        d.rounded_rectangle((584, h // 2 - 179, 944, h // 2 + 179), 7, outline="#9bb2c1", width=1)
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
        if winter:
            for k in range(24):
                x = 28 + (k * 83 + j * 7) % 900
                y = 31 + (k * 47 + j * 11) % max(40, h - 54)
                r = 1 if k % 4 else 2
                d.ellipse((x-r, y-r, x+r, y+r), fill="#d9f3ff")
            d.line((28, 27, 932, 27), fill="#d9f3ff", width=1)
        if profile_frame:
            edge = {"signal": color, "polar": "#a2e8ff", "gold": "#f8c667"}.get(profile_frame, "#657582")
            d.rounded_rectangle((2, 2, 957, h - 3), 9, outline=edge, width=2)
            if profile_frame != "base":
                for x, dx in ((6, 1), (953, -1)):
                    for y, dy in ((6, 1), (h - 7, -1)):
                        d.line([(x + dx * 54, y), (x, y), (x, y + dy * 16)], edge, 4)
                        if profile_frame == "gold":
                            d.line((x + dx * 61, y, x + dx * 79, y), edge, 4)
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
