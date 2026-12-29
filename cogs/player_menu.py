"""Private Discord pages. All mutations resolve the caller again on click."""
from datetime import datetime
import time
import bunker_player
from core.engine import MSK
from core import progress

MENU = ["me.mission|Задание", "me.badges|Витрина", "me.season|Пропуск",
        "me.look|Титул и рамка", "me.history|История", "me.activity|Активность",
        "me.thanks|Поблагодарить", "me.wallet|Кошелёк", "shop|Фоны", "steam9|Steam"]


def date(t):
    return datetime.fromtimestamp(t, MSK).strftime("%d.%m.%Y") if t else "нет записи"


def card(s, u, roles):
    p = s["users"][u]
    _, cups, _ = progress.history(s, u, int(time.time()))
    look = progress.cosmetics(s, p, u, cups, {str(r.id) for r in roles})
    label = look["titles"][look["title"]]
    pins = "  /  ".join(progress.BADGES[k][0] for k in look["pins"])
    joined = progress.joined(s, u, p)
    rows = [f"В клане с {date(joined)}" if joined else "Дата приёма неизвестна"]
    rows[0] += f"  •  Репутация {p.get('rep', 0)}"
    if pins:
        rows.append("★  " + pins)
    return label, look["frame"], rows


def clean(text):
    return " ".join(str(text).replace("|", "·").replace("@", "＠").replace(chr(96), "'").split())[:65]


def menu(d, key, page=0):
    buttons, lines = [], []

    def change(op, value, label):
        buttons.append(f"me.do.{op}.{value}.{d['rev']}.{d['today']}|{label}")

    def part(items):
        last = max(0, (len(items)-1)//10)
        index = max(0, min(page, last))
        if last:
            lines.append(f"Страница {index + 1} / {last + 1}")
        if index:
            buttons.append(f"me.{key}.{index-1}|← Назад")
        if index < last:
            buttons.append(f"me.{key}.{index+1}|Далее →")
        return items[index*10:index*10+10]

    if key == "badges":
        lines.append("ВИТРИНА · Выберите до трёх открытых знаков. Нажмите снова, чтобы снять.")
        for a in d["badges"]:
            pinned = a["key"] in d["pins"]
            mark = "★" if pinned else "✓" if a["open"] else "○"
            lines.append(f"{mark} {a['name']} · {a['hint']}")
            if a["open"]:
                change("pin", a["key"], ("Снять · " if pinned else "В витрину · ") + a["name"])
        buttons.append("me.look|Титул и рамка")
    elif key == "look":
        lines.append("ТИТУЛ · " + d["titles"][d["title"]])
        for k, label in d["titles"].items():
            if k != d["title"]:
                change("title", k, "Титул · " + ("Авто / " if k == "auto" else "") + label)
        for f in d["frames"]:
            lines.append(("✓ " if f["key"] == d["frame"] else "· ") + f["name"]
                         + ("" if f["open"] else f" · нужно знаков {f['need']}"))
            if f["open"] and f["key"] != d["frame"]:
                change("frame", f["key"], "Рамка · " + f["name"])
        buttons.append("shop|Фоны профиля")
    elif key == "season":
        lines.extend([f"ПРОПУСК · {d['season']} · ступень {d['tier']}/10",
                      "Каждые 100 BP дают 25 скрапа. Начисление автоматическое."])
        for n in range(1, 11):
            state = "выплачено" if d["paidTier"] >= n else "в очереди" if d["tier"] >= n else "закрыто"
            lines.append(f"{n*100} BP · {state}")
        lines.extend([f"С понедельника · {d['minutes']}/180 мин в голосе",
                      "50 XP и 50 скрапа · " + ("получено" if d["weeklyPaid"] else "автоматически при выполнении")])
        buttons.extend(["me.badges|Достижения", "me.mission|Задание"])
    elif key == "mission":
        lines.extend([f"ЛИЧНОЕ ЗАДАНИЕ · +{d['reward']} скрапа",
                      "Одно задание в день. Считается активность после выбора. Заберите награду до 00:00 МСК."])
        m = d["mission"]
        if not m:
            for a in d["choices"]:
                if a["available"]:
                    change("start", a["key"], a["name"])
                else:
                    lines.append(a["name"] + " · недостаточно дневного лимита")
        else:
            lines.append(f"{m['name']} · {m['count']}/{m['goal']} {m['unit']}")
            if m["paid"]:
                lines.append("Награда получена.")
            elif m["ready"]:
                change("claim", m["key"], "Забрать награду")
        buttons.append("me.mission|Обновить")
    elif key == "activity":
        for period, row in zip(("7 дней", "30 дней", "Вайп"), d["periods"]):
            lines.append(f"{period} · с {row['first']}\nГолос {row['voice']//60} мин · "
                         f"Сообщения {row['msg']} · Сборы {row['event']} · Рейды {row['raid']} · Контракты {row['done']}")
            if row["approximate"]:
                lines.append("Первый день вайпа учтён целиком.")
        buttons.append("me.history|История")
    elif key in ("history", "cups"):
        cup = key == "cups"
        rows = d["cups" if cup else "raids"]
        lines.append(("ТУРНИРЫ" if cup else "РЕЙДЫ") + f" · {len(rows)}")
        for r in part(rows):
            note = r["result"] + " · " + r["mode"] if cup else f"{r['bp']:+} BP"
            lines.append(f"{date(r['at'])} · {clean(r['name'])} · {note}")
        if not rows:
            lines.append("Зачтённых участий пока нет.")
        buttons.append("me.history|Рейды" if cup else "me.cups|Турниры")
    elif key == "thanks":
        lines.extend([f"РЕПУТАЦИЯ · {d['rep']}", "Одна благодарность в день за общий сбор или турнир в одной команде за 30 дней. Повторно тому же игроку можно сказать спасибо через 7 суток."])
        if d["thanked"]:
            lines.append("Сегодня вы уже поблагодарили игрока.")
        elif not d["peers"]:
            lines.append("Сейчас нет подходящих участников.")
        for m in part(d["peers"]):
            change("thanks", m["id"], f"{clean(m['name'])} · {m['id'][-4:]}")
    elif key == "wallet" and d["log"]:
        lines.append("КОШЕЛЁК · последние операции")
        rows = [f"{date(r['at'])} · {clean(r['reason'])} · {r['bp']:+} BP · {r['xp']:+} XP · "
                f"{r['scrap']:+} скр. · остаток {r['balance']}" for r in d["wallet"]]
        lines.extend(part(rows + [clean(line) for line in d["legacy"]]) or ["Начислений пока нет."])
    else:
        raise ValueError("Раздел недоступен. Откройте /profile.")
    return "\n".join(lines), [*buttons, "me|Мой профиль"]


async def show(b, i, args):
    u = str(i.user.id)
    key, page = args[0], 0
    if key == "do":
        if len(args) != 5 or not args[3].isdigit() or args[1] == "skin":
            raise ValueError("Откройте /profile заново.")
        _, op, value, rev, today = args
        bunker_player.commit(b, i.guild, u, op, value, int(rev), today)
        key = {"pin": "badges", "title": "look", "frame": "look",
               "thanks": "thanks", "start": "mission", "claim": "mission"}[op]
    elif len(args) > 1 and args[1].isdigit():
        page = int(args[1])
    d = bunker_player.snapshot(b, i.guild, u)
    text, buttons = menu(d, key, page)
    return await b.reply(i, text, buttons)
