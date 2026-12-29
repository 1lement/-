"""Readable animated tournament bracket cards for Discord attachments.

The renderer is a projection of the saved cup state. It never mutates the
bracket, chooses a new draw, or changes the tournament revision.
"""
from __future__ import annotations

import io
import math
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter

from .art import font
from .industrial_motion import FRAMES


WIDTH = 1600
VERSION = "bunker-bracket-gif-v1"
HEADER = 124
FOOTER = 46
CARD_HEIGHT = 92
GAP = 18
BACKGROUND = (10, 15, 20)
PANEL = (22, 31, 39)
PANEL_ALT = (27, 38, 47)
EDGE = (67, 87, 100)
TEXT = (239, 244, 241)
MUTED = (155, 172, 181)
ACCENT = (214, 162, 81)
ACTIVE = (102, 206, 166)
WARNING = (237, 137, 91)


def _short(value, limit):
    value = " ".join(str(value or "").split())
    return value if len(value) <= limit else value[: max(1, limit - 1)].rstrip() + "…"


def _names(c):
    names = dict(c.get("players", {}))
    for key, members in c.get("teams", {}).items():
        label = "Команда " + str(key)[1:] if str(key).startswith("t") else str(key)
        names[key] = label
    return names


def _entrant(c, key, limit=28):
    if not key:
        return "Ожидание"
    names = _names(c)
    name = names.get(key, str(key))
    if key in c.get("teams", {}):
        members = c.get("teams", {}).get(key, [])
        detail = ", ".join(str(c.get("players", {}).get(uid, uid)) for uid in members)
        return _short(name + (" · " + detail if detail else ""), limit)
    return _short(name, limit)


def _round_name(size):
    return {
        16: "1/8 ФИНАЛА",
        8: "ЧЕТВЕРТЬФИНАЛ",
        4: "ПОЛУФИНАЛ",
        2: "ФИНАЛ",
        1: "ЧЕМПИОН",
    }.get(size, "РАУНД")


def _score(c, a, j, pair):
    values = c.get("scores", {}).get(f"{a}.{j}", {})
    if c.get("bestOf", 1) == 1:
        return ""
    return "  " + " : ".join(str(values.get(key, 0)) for key in pair)


def _status(c, a, j, pair, winner):
    if len(pair) == 2 and pair[0] and not pair[1] and a == 0:
        return "ПРОХОД БЕЗ ИГРЫ", ACTIVE
    if winner:
        return "ЗАВЕРШЁН", ACTIVE
    if all(pair):
        return "МАТЧ ГОТОВ", ACCENT
    if any(pair):
        return "ЖДЁМ СОПЕРНИКА", MUTED
    return "ОЖИДАНИЕ", MUTED


def _participants(c):
    rounds = c.get("rounds", [])
    if not rounds:
        return len(c.get("players", {}))
    return sum(len(c.get("teams", {}).get(key, [key])) for key in rounds[0] if key)


def _room_mode(c):
    if c.get("teamSize", 1) > 1:
        return "комната на матч" if c.get("roomPolicy", c.get("room_policy")) == "match" else "комната на команду"
    return "комната на матч" if c.get("mode") == "pair" else "личная комната"


def _bye_count(c):
    if not c.get("rounds"):
        return 0
    return sum(
        len(pair) == 2 and bool(pair[0]) != bool(pair[1])
        for _, pair in _match_rows(c, 0)
    )


def _draw_text(draw, xy, text, size, fill, *, anchor="lt", limit=None):
    if limit is not None:
        text = _short(text, limit)
    draw.text(xy, text, font=font(size), fill=fill, anchor=anchor)


def _card(draw, x, y, width, c, a, j, pair, winner, active_match):
    status, colour = _status(c, a, j, pair, winner)
    if winner:
        fill = (24, 45, 50)
    elif all(pair):
        fill = (38, 39, 31)
    else:
        fill = PANEL
    draw.rounded_rectangle((x, y, x + width, y + CARD_HEIGHT), radius=9,
                           fill=fill, outline=colour if active_match else EDGE,
                           width=3 if active_match else 1)
    title = "БРОНЗА" if a == len(c.get("rounds", [])) - 1 and c.get("bronzeEnabled") else f"МАТЧ {a + 1}.{j + 1}"
    _draw_text(draw, (x + 12, y + 9), title, 15, ACCENT if active_match else MUTED)
    _draw_text(draw, (x + width - 12, y + 9), status, 13, colour, anchor="ra")
    first, second = pair if len(pair) == 2 else (pair[0] if pair else None, None)
    names = [_entrant(c, first), _entrant(c, second) if second else "АВТОПРОХОД"]
    for row, key in enumerate((first, second)):
        yy = y + 34 + row * 25
        row_fill = ACTIVE if winner and key == winner else TEXT if key else MUTED
        marker = "✓ " if winner and key == winner else ""
        _draw_text(draw, (x + 14, yy), marker + names[row], 18, row_fill, limit=30)
    score = _score(c, a, j, [key for key in pair if key])
    if score:
        _draw_text(draw, (x + width - 12, y + 70), score, 15, TEXT, anchor="ra")


def _match_rows(c, a):
    row = c.get("rounds", [])[a]
    return [(j, row[j * 2 : j * 2 + 2]) for j in range(len(row) // 2)]


def render(c):
    """Return a compact animated GIF that explains the complete bracket."""
    rounds = c.get("rounds", [])
    if not rounds:
        # A registration card remains useful before the draw exists.
        rounds = [[None, None]]
    columns = len(rounds)
    has_bronze = bool(c.get("bronzeEnabled") and len(rounds) >= 3)
    width = WIDTH
    top = HEADER
    matches = max(1, len(rounds[0]) // 2)
    available = max(420, matches * (CARD_HEIGHT + GAP) + 32)
    height = top + available + FOOTER + (CARD_HEIGHT + 22 if has_bronze else 0)
    col_gap = 18
    col_width = (width - 48 - col_gap * (columns - 1)) // columns
    frames = []

    for frame_no in range(FRAMES):
        image = Image.new("RGB", (width, height), BACKGROUND)
        draw = ImageDraw.Draw(image)
        for y in range(0, height, 32):
            draw.line((0, y, width, y), fill=(18, 27, 34), width=1)
        for x in range(0, width, 64):
            draw.line((x, 0, x - 200, height), fill=(18, 27, 34), width=1)
        glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        sweep = int(-220 + (width + 440) * frame_no / max(1, FRAMES - 1))
        gd.polygon(((sweep, 0), (sweep + 80, 0), (sweep + 420, height),
                    (sweep + 340, height)), fill=(*ACCENT, 23))
        image = Image.alpha_composite(image.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(24))).convert("RGB")
        draw = ImageDraw.Draw(image)
        draw.line((24, 28, width - 24, 28), fill=EDGE, width=1)
        draw.line((24, 30, 310, 30), fill=ACCENT, width=3)
        title = _short(c.get("name", "Турнир"), 42)
        phase = {"open": "РЕГИСТРАЦИЯ", "preparing": "ПОДГОТОВКА", "live": "ИДЁТ", "done": "ЗАВЕРШЁН", "short": "МАЛО УЧАСТНИКОВ", "cancelled": "ОТМЕНЁН"}.get(c.get("phase"), str(c.get("phase", "")).upper())
        _draw_text(draw, (34, 43), "/// BUNKER  •  TOURNAMENT BRACKET", 16, ACCENT)
        _draw_text(draw, (34, 70), title, 34, TEXT, limit=42)
        byes = _bye_count(c)
        subtitle = (f"{c.get('teamSize', 1)}×{c.get('teamSize', 1)} · BO{c.get('bestOf', 1)}  •  "
                    f"{_participants(c)} участников  •  {phase}  •  {_room_mode(c)}"
                    + (f"  •  автопроходов: {byes}" if byes else ""))
        _draw_text(draw, (width - 34, 74), subtitle, 17, MUTED, anchor="ra", limit=92)

        for a, row in enumerate(rounds):
            x = 24 + a * (col_width + col_gap)
            round_title = "СТАРТОВЫЕ МЕСТА" if not c.get("rounds") else _round_name(len(row))
            _draw_text(draw, (x + 4, top - 26), round_title, 15, ACCENT, limit=22)
            rows = _match_rows(c, a) if c.get("rounds") else [(0, [None, None])]
            count = max(1, len(rows))
            slot = available / count
            for j, pair in rows:
                y = top + j * slot + (slot - CARD_HEIGHT) / 2
                winner = c.get("rounds", [])[a + 1][j] if c.get("rounds") and a + 1 < len(c["rounds"]) else None
                active_match = bool(all(pair) and not winner and c.get("phase") == "live")
                _card(draw, x, int(y), col_width, c, a, j, pair, winner, active_match)
                if a + 1 < columns:
                    next_x = x + col_width
                    next_slot = available / max(1, len(_match_rows(c, a + 1)))
                    target_y = top + (j // 2) * next_slot + (next_slot - CARD_HEIGHT) / 2
                    draw.line((x + col_width, int(y + CARD_HEIGHT / 2), next_x + col_gap // 2, int(target_y + CARD_HEIGHT / 2)), fill=EDGE, width=2)

        if has_bronze:
            pair = []
            from . import cup_rules as rules
            pair = rules.bronze_pair(c)
            if pair:
                x = 24 + (columns - 1) * (col_width + col_gap)
                y = top + available + 14
                winner = c.get("bronzeWinner")
                _card(draw, x, int(y), col_width, c, len(rounds) - 1, 0, pair, winner, bool(pair and not winner and c.get("phase") == "live"))
        _draw_text(draw, (34, height - 28), "Пары сохраняются после жеребьёвки  •  Сетка обновляется автоматически", 14, MUTED, limit=100)
        _draw_text(draw, (width - 34, height - 28), "BUNKER  /  LIVE", 14, ACCENT, anchor="ra")
        # A small progress mark keeps every animation frame distinct after
        # GIF palette encoding and also gives viewers a quiet motion cue.
        draw.line((34, height - 8, 34 + frame_no * 3, height - 8), fill=ACCENT, width=2)
        frames.append(image.quantize(128, method=Image.Quantize.FASTOCTREE))

    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], loop=0,
                   duration=125, optimize=False)
    return out.getvalue()

