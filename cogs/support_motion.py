"""Small animated instrument icons in the right-hand window of the support card."""

from math import sin, cos, pi


def instrument(d, style, a, color, y):
    x = 763

    def xy(i, j):
        return (int(x + i), int(y + j))

    def box(i, j, k, l):
        return [xy(i, j), xy(k, l)]

    def line(points, w=4, c=None):
        d.line([xy(*p) for p in points], fill=c or color, width=w, joint="curve")

    dark = "#0b1a23"
    light = "#e7fff9"
    d.ellipse(box(-98, -98, 98, 98), fill=dark, outline="#40606a", width=3)
    for n in range(3):
        deg = 120 * n + a * 180 / pi
        d.arc(box(-92, -92, 92, 92), deg, deg + 76, color, 3)
    if style == "centre":
        d.rounded_rectangle(box(-55, -27, 55, 49), 10, outline=color, width=5)
        line([(-38, -27), (-25, -61)])
        d.ellipse(box(-42, -9, 1, 34), outline=light, width=4)
        for r in range(5):
            line([(13, 1 + r * 7), (39, 1 + r * 7)], 3)
        for r in range(3):
            radius = 17 + r * 10 + int(4 * sin(a))
            d.arc(
                box(-24 - radius, -43 - radius, -24 + radius, -43 + radius),
                218,
                313,
                color,
                3,
            )
    elif style in ("anon", "work", "open"):
        d.rounded_rectangle(box(-42, -56, 42, 56), 7, outline=color, width=4)
        for i in range(5):
            line([(-28, -37 + 17 * i), (21 - (i % 2) * 14, -37 + 17 * i)], 4, light)
        if style == "anon":
            d.arc(box(-6, 0, 29, 44), 180, 360, color, 6)
            d.rounded_rectangle(box(-15, 18, 40, 52), 6, fill=color)
            d.ellipse(box(8, 29, 17, 40), fill=dark)
        pos = int(46 * sin(a))
        line([(-54, pos), (54, pos)], 4)
    elif style in ("report", "boss"):
        off = 8 * sin(a)
        line(
            [
                (-54, -33 + off),
                (39, -33 - off),
                (42, 12 - off),
                (-50, 12 + off),
                (-54, -33 + off),
            ]
        )
        line([(-12, 15), (-12, 37), (-40, 37), (-40, 54)])
        d.ellipse(box(27, -25 - off, 53, 6 - off), outline=light, width=5)
        for j in range(3):
            line([(54, off + j * 6 - 18), (72, off + j * 11 - 21)], 2)
    elif style == "tech":
        for i in range(10):
            t = a + i * pi / 5
            line([(40 * cos(t), 40 * sin(t)), (57 * cos(t), 57 * sin(t))], 14)
        d.ellipse(box(-42, -42, 42, 42), outline=color, width=12)
        d.ellipse(box(-16, -16, 16, 16), outline=light, width=5)
    elif style == "idea":
        d.rounded_rectangle(box(-25, -25, 25, 25), 6, outline=light, width=3)
        for i in range(8):
            t = i * pi / 4
            line([(25 * cos(t), 25 * sin(t)), (60 * cos(t), 60 * sin(t))], 3)
            r = 42 + 17 * cos(a + t)
            d.ellipse(
                box(r * cos(t) - 5, r * sin(t) - 5, r * cos(t) + 5, r * sin(t) + 5),
                fill=color,
            )
    elif style == "archive":
        for n in range(3):
            w = 46 + int(6 * cos(a + 2 * n))
            h = -51 + 35 * n
            d.rounded_rectangle(box(-w, h, w, h + 29), 4, outline=color, width=4)
            line([(-10, h + 13), (10, h + 13)], 4, light)
    elif style in ("done", "reject"):
        r = 54 + int(4 * sin(a))
        d.ellipse(box(-r, -r, r, r), outline=color, width=6)
        if style == "done":
            line([(-32, 0), (-8, 24), (35, -25)], 9, light)
        else:
            line([(-25, -25), (25, 25)], 9)
            line([(-25, 25), (25, -25)], 9)
    else:
        for i in range(-6, 7):
            h = int(9 + 31 * abs(sin(a + i * 0.6)))
            line([(i * 9, -h), (i * 9, h)], 5)
