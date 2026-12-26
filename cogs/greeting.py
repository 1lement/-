import logging
from PIL import Image, ImageDraw, ImageOps, ImageSequence
from ..cogs.art import font, write
from functools import lru_cache
import math, io


def scene(outgo):
    color = "#D6A251" if outgo else "#84CC16"
    for k in range(24):
        im = Image.new("RGB", (960, 382), "#151412")
        d = ImageDraw.Draw(im)
        w = math.tau * k / 24
        v = (1 - math.cos(w)) / 2
        for y in range(382):
            f = y / 382
            shade = (
                (int(47 + 146 * f), int(36 + 62 * f), int(27 + 23 * f))
                if outgo
                else (int(43 + 133 * f), int(42 + 83 * f), int(32 + 45 * f))
            )
            d.line((480, y, 960, y), shade)
        d.ellipse(
            (719, 87 + 38 * v, 824, 192 + 38 * v), "#F4C083" if outgo else "#FFE0AA"
        )
        for j in range(3):
            pts = [
                (
                    x,
                    178
                    + j * 40
                    + int(
                        21 * math.sin(x * 0.025 + j * 2)
                        + 11 * math.cos(x * 0.054 + j)
                        + 6 * math.sin(x * 0.16)
                    ),
                )
                for x in range(480, 970, 4)
            ]
            d.polygon(
                pts + [(960, 383), (480, 383)],
                (
                    ["#75503B", "#47342A", "#24211D"][j]
                    if outgo
                    else ["#6C6750", "#454739", "#24211D"][j]
                ),
            )
        for x, h in [(625, 99), (650, 75), (845, 94), (873, 145), (900, 83), (823, 62)]:
            for j in range(4):
                y = 300 - h + j * h // 5
                r = h // 8 + j * 4
                d.polygon([(x, y), (x - r, y + h // 2), (x + r, y + h // 2)], "#151412")
        if outgo:
            for j in range(3):
                x = 730 + 37 * j + 22 * math.sin(w)
                y = 63 + j * 11
                d.line((x - 9, y, x, y + 3, x + 9, y - 4 * math.cos(w)), "#252531", 3)
            d.rectangle((672, 270, 766, 310), "#12171c")
            d.rectangle((686, 238, 742, 272), "#12171c")
            for j in range(3):
                d.rectangle((693 + 15 * j, 247, 699 + 15 * j, 257), color)
            d.line((728, 247, 728, 151), "#171c26", 4)
            for j in range(3):
                r = 9 + j * 10 + 5 * v
                d.arc((728 - r, 151 - r, 728 + r, 151 + r), 210, 330, color, 2)
        else:
            for side in (-1, 1):
                x = int(748 + side * (45 + 105 * v))
                left, right = (480, x) if side < 0 else (x, 960)
                d.rectangle((left, 0, right, 382), "#4B443B")
                for y in range(0, 382, 52):
                    d.rectangle((left, y, right, y + 2), "#151412")
                    d.ellipse(
                        (x - side * 28 - 4, y + 12, x - side * 28 + 4, y + 20),
                        "#776B59",
                    )
                d.line((x, 0, x, 382), color, 6)
                for y in range(-10, 400, 40):
                    d.line((x - side * 18, y, x - side * 5, y + 18), "#efa350", 7)
        for x in range(480, 706):
            strip = im.crop((x, 0, x + 1, 382))
            im.paste(
                Image.blend(
                    Image.new("RGB", (1, 382), "#151412"),
                    strip,
                    ((x - 480) / 226) ** 1.6,
                ),
                (x, 0),
            )
        for j in range(36):
            x = 570 + (j * 57) % 385
            y = int((j * 91 - 382 * k / 24) % 382)
            d.ellipse((x, y, x + 2, y + 2), color)

        yield im


def greeting(outgo, name, stamp, extra, avatar=None):
    color = "#D6A251" if outgo else "#84CC16"
    portrait = None
    if avatar:
        try:
            with Image.open(io.BytesIO(avatar)) as source:
                portrait = ImageOps.fit(source.convert("RGB"), (88, 88))
        except Exception:
            logging.info(
                "Операция пропущена, используется резервный вариант", exc_info=True
            )
    mask = Image.new("L", (88, 88))
    ImageDraw.Draw(mask).ellipse((0, 0, 87, 87), 255)
    frames = []
    for k, frame in enumerate(scene(outgo)):
        im = frame.copy()
        d = ImageDraw.Draw(im)
        write(d, 40, 38, "///   БУНКЕР    •    КОНСОЛЬ", 18, color, 490)
        write(
            d,
            38,
            103,
            "ДО ВСТРЕЧИ," if outgo else "ДОБРО ПОЖАЛОВАТЬ,",
            39,
            "#faf6e9",
            515,
        )
        write(d, 36, 160, name, 72, color, 500)
        write(
            d,
            40,
            251,
            "Спасибо за время вместе!" if outgo else "Первый шаг   →   # устав",
            24,
            "#eff5ee",
            500,
        )
        write(d, 40, 292, extra, 19, color, 510)
        write(d, 40, 340, stamp, 16, "#a8b8c0", 485)
        if portrait:
            im.paste(portrait, (795, 247), mask)
            d.arc((790, 242, 888, 340), k * 9, k * 9 + 280, color, 3)
        frames.append(im.quantize(128, method=2))
    out = io.BytesIO()
    frames[0].save(
        out, "GIF", save_all=True, append_images=frames[1:], duration=125, loop=0
    )
    return out.getvalue()
