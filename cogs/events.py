from ..core import window as private_window
import logging

"""Private archive, participation and weekly statistics, Moscow time."""

import time, io, json, logging
from datetime import datetime, timedelta
import discord as d
from ..core.engine import MSK


def label(e, v):
    return (
        (["Захожу", "На базе"] if e["type"] == "Антирейд" else ["Участвую", "Опоздаю"])[
            v
        ]
        if v in (0, 1)
        else {2: "Отказ", 3: "Резерв"}.get(v, "Без ответа")
    )


def date(t):
    return (
        datetime.fromtimestamp(t, MSK).strftime("%d.%m.%Y %H:%M") if t else "нет данных"
    )


def threshold(e):
    return min(
        1800, max(1, (min(e["end"], e.get("finished", e["end"])) - e["start"]) // 2)
    )


def credited(e):
    if e["cancel"] or not e["closed"]:
        return set()
    return {
        u
        for u in e.get("result", {})
        if e["votes"].get(u, 4) < 2
        and (u in e.get("manual", {}) or e["seconds"].get(u, 0) >= threshold(e))
    }


def week(s, offset, now=None):
    today = datetime.fromtimestamp(time.time() if now is None else now, MSK)
    start = today.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
        days=today.weekday() + offset * 7
    )
    end = start + timedelta(days=7)
    items = [
        (key, e)
        for key, e in s["events"].items()
        if start.timestamp() <= e["start"] < end.timestamp() and e["closed"]
    ]
    items.sort(key=lambda z: z[1]["start"], reverse=True)
    done = [(k, e) for k, e in items if not e["cancel"] and e.get("mid")]
    return (
        start.strftime("%d.%m.%Y")
        + " — "
        + (end - timedelta(days=1)).strftime("%d.%m.%Y"),
        done,
        sum(e["cancel"] for _, e in items),
    )


def summary(s, offset, now=None):
    period, items, cancel = week(s, offset, now)
    groups = [credited(e) for _, e in items]
    visitors = set().union(*groups)
    return (
        4,
        "СБОРЫ НЕДЕЛИ",
        [
            period + "  •  МСК",
            f"Проведено  {len(items)}    /    Отменено  {cancel}",
            "Из них антирейдов  " + str(sum(e["type"] == "Антирейд" for _, e in items)),
            f"Участников с зачётом  {len(visitors)}",
            "Зачтено посещений  " + str(sum(map(len, groups))),
            "Без итогов за неделю" if not items else "Подробности по кнопкам ниже",
        ],
    )


def pages(prefix, n, total):
    return ([f"{prefix}.{n - 1}|Назад"] if n else []) + (
        [f"{prefix}.{n + 1}|Далее"] if n + 1 < total else []
    )


def status(e, u):
    v = e["votes"].get(u, 4)
    if e["cancel"]:
        return "Отменён · без начислений"
    if e["closed"]:
        if u in credited(e):
            return "Явка подтверждена"
        if u in e.get("result", {}):
            return {2: "Штраф за отказ", 4: "Штраф за отсутствие ответа"}.get(
                v, "Штраф за неявку"
            )
        if e.get("gap"):
            return "Неполные данные · без штрафа"
        if u in e["free"]:
            return "Освобождён от штрафа"
        return "Без начислений"
    if v == 3:
        line = [a for a in e.get("waiting", []) if e["votes"].get(a) == 3]
        return "Резерв" + (f" · место {line.index(u) + 1}" if u in line else "")
    if v == 2:
        return "Отказ записан"
    if not e["mid"]:
        return "Объявление ещё не доставлено"
    return label(e, v)


def personal(e, u):
    return f"{status(e, u)} · {e['seconds'].get(u, 0) // 60} из {threshold(e) // 60} мин · {e.get('result', {}).get(u, 0):+} BP"


async def display(b, i, k, a, x, mod, u):
    s = b.s
    if k in ("weekly", "mineweek"):
        off = int(a[0]) if a else 0
        b.check(0 <= off <= 52, "Откройте рейтинг заново.")
        n = int(a[1]) if len(a) > 1 else 0
        _, items, _ = week(s, off)
        if k == "mineweek":
            items = [
                (key, e) for key, e in items if u in e["invited"] or u in e["votes"]
            ]
        lines = []
        for key, e in items[n * 7 : n * 7 + 7]:
            row = f"№{key} · {date(e['start'])} · {e['type']}"
            lines.append(
                row
                + "\n"
                + (
                    personal(e, u)
                    if k == "mineweek"
                    else f"Зачтено {len(credited(e))} · {e.get('reason', '')[:64]}"
                )
            )
        btn = pages(f"{k}.{off}", n, (len(items) + 6) // 7)
        btn += [
            f"mineweek.{off}|Моя явка" if k == "weekly" else f"weekly.{off}|Все сборы"
        ]
        if off:
            btn.append(f"{k}.{off - 1}|Новее")
        if off < 52:
            btn.append(f"{k}.{off + 1}|Неделей раньше")
        return await b.reply(
            i,
            "\n".join(lines) or "За этот период завершённых сборов по запросу нет.",
            btn,
            summary(s, off),
        )
    b.check(mod, "Детальный архив доступен штабу. Откройте «Моя явка» в рейтинге.")
    if k == "evarchive":
        n = int(a[0]) if a else 0
        items = list(reversed(list(s["events"].items())))
        lines = []
        btn = []
        for key, e in items[n * 8 : n * 8 + 8]:
            state = (
                "Отмена"
                if e["cancel"]
                else "Итог"
                if e["closed"]
                else "В работе"
                if e["mid"]
                else "Не опубликован"
            )
            lines.append(
                f"№{key} · {date(e['start'])} · {e['type']} · {state} · {e.get('reason', '')[:64]}"
            )
            btn.append(f"evdetail.{key}|№{key}")
        return await b.reply(
            i,
            "**Архив сборов · МСК**\n" + ("\n".join(lines) or "Сборов ещё не было."),
            btn
            + pages("evarchive", n, (len(items) + 7) // 8)
            + ["evfind|Найти по номеру"],
        )
    key = x[0].lstrip("№# ") if k == "evfind" else a[0]
    e = s["events"].get(key)
    b.check(e, "Сбор с таким номером не найден. Проверьте номер в архиве.")
    if k == "evtrail":
        history = e.get("history", [])
        page = int(a[1]) if len(a) > 1 else 0
        lines = [f"**История ответов · сбор №{key} · МСК**"]
        for row in history[page * 12 : page * 12 + 12]:
            who = row["user"]
            desc = (
                "Зачёт штабом"
                if row.get("manual")
                else "Освобождение"
                if row.get("exempt")
                else label(e, row.get("previous")) + " → " + label(e, row["answer"])
            )
            if row.get("reserve"):
                desc += " · из резерва"
            if row.get("answer") == 3:
                desc += " · выбран ответ «" + label(e, row.get("requested")) + "»"
            lines.append(
                f"{date(row['at'])} · {b.nick(i.guild, who)[:26]} ({who}) · {desc}"
            )
        if not history:
            lines.append(
                "Изменения не записаны. Для старых сборов доступны только ранее сохранённые итоги."
            )
        return await b.reply(
            i,
            "\n".join(lines),
            pages(f"evtrail.{key}", page, (len(history) + 11) // 12)
            + [f"evdetail.{key}|Назад к сбору"],
        )
    if k == "evexport":
        data = json.dumps(e, ensure_ascii=False, indent=2).encode()
        return await private_window.follow(i,
            "Полная запись сбора. Не пересылайте личные данные за пределы штаба.",
            ephemeral=True,
            file=d.File(io.BytesIO(data), filename=f"event-{key}.json"),
        )
    n = int(a[1]) if len(a) > 1 else 0
    users = list(dict.fromkeys([*e["votes"], *e["invited"]]))
    lines = [
        f"**№{key} · {e['type']} · {e.get('reason', '')}**",
        f"Начало {date(e['start'])} · Конец {date(e.get('finished', e['end']))} МСК",
        f"Опубликовано {date(e.get('posted'))} · Организатор {e.get('creator', 'нет данных')}",
        f"Итог — {e.get('outcome') or ('Отменён' if e['cancel'] else 'Завершён' if e['closed'] else 'Открыт')} · {e.get('closer', '—')}",
        f"Зачтено {len(credited(e))} · Ответов {len(e['votes'])} · Приглашено {len(e['invited'])} · Без ответа {len(set(e['invited']) - set(e['votes']))}",
        f"Порог {threshold(e)} с · {'данные неполные' if e['gap'] else 'нет отметки о сбое'}",
    ]
    for uid in users[n * 7 : n * 7 + 7]:
        lines.append(
            f"{b.nick(i.guild, uid)[:32]} ({uid}) · {label(e, e['votes'].get(uid, 4))} · {personal(e, uid)}"
        )
    btn = pages(f"evdetail.{key}", n, (len(users) + 6) // 7) + [
        f"evtrail.{key}|История ответов",
        f"evexport.{key}|Выгрузить JSON",
        "evarchive|К списку",
    ]
    if not e["closed"] and e["type"] == "Антирейд":
        btn.append(f"stop.{key}|Снять тревогу")
    if not e["closed"]:
        btn.append(f"cancel.{key}|Отменить сбор")
    return await b.reply(i, "\n".join(lines), btn)


async def cleanup(b, g, key, e):
    if not e.get("purge") or not e["closed"]:
        return
    if time.time() < e.get("retry_delete", 0):
        return
    # Always commit the final balances and results before touching Discord.
    b.db.save()
    c = g.get_channel(e.get("channel") or b.s["channels"].get("сборы", 0))
    if not c:
        e["retry_delete"] = int(time.time()) + 600
        return
    try:
        if e.get("mid"):
            await c.get_partial_message(e["mid"]).delete()
    except d.NotFound:
        logging.info(
            "Операция пропущена, используется резервный вариант", exc_info=True
        )
    except Exception as exc:
        e["retry_delete"] = int(time.time()) + 120
        if not e.get("delete_error"):
            e["delete_error"] = type(exc).__name__
            b.journal.emit(
                "actions",
                "Не удалено объявление",
                f"Сбор №{key}. Итог сохранён. Проверьте право бота удалять сообщения в сборах.",
            )
        logging.exception("Удаление сбора %s", key)
        return
    e.update(purge=False, removed=int(time.time()))
    b.s["panels"].pop("event" + key, None)
    b.db.save()


async def report(b, g):
    c = b.chan(g, "рейтинг")
    if not c:
        return
    panels = b.s["panels"]
    previous = panels.get("week76", {})
    if not previous.get("periods"):
        previous.pop("pin_checked", None)
    await b.publish(c, "week76", *b.bunker.stats_panel(b))
    current = panels.get("week76", {})
    if not current.get("id"):
        return
    current["periods"] = True
    legacy = panels.get("статистика", {}).get("id")
    old = b.chan(g, "статистика")
    if legacy and legacy != current["id"] and old:
        try:
            msg = await old.fetch_message(legacy)
            if msg.author.id != g.me.id or not any(
                str(getattr(item, "custom_id", "")).startswith("b7:stats9.")
                for row in msg.components for item in row.children
            ):
                return
            await msg.delete()
        except d.NotFound:
            logging.info("Старая панель статистики уже удалена")
        except d.HTTPException:
            logging.exception("Перенос статистики в рейтинг")
            return
    panels.pop("статистика", None)
    b.s["channels"].pop("статистика", None)
    b.db.save()


async def reserve(b, g, e, key):
    while e.get("notify") and not e["closed"]:
        u = e["notify"].pop(0)
        if e["votes"].get(u, 4) not in (0, 1):
            continue
        member = g.get_member(int(u))
        if member:
            try:
                await member.send(
                    f"Сбор №{key} · для вас освободилось место. Вы в основном составе. Штрафы отключены. Начало <t:{e['start']}:F>."
                )
            except d.HTTPException:
                b.journal.emit(
                    "actions",
                    "Не удалось уведомить резерв",
                    f"Сбор №{key}, участник {u}. Личные сообщения недоступны.",
                )
        b.db.save()


def marked(e, uid):
    return uid in e.get("manual", {}) or (
        e["votes"].get(uid, 4) < 2 and e["seconds"].get(uid, 0) >= threshold(e)
    )


async def picker(b, i, action, args):
    now = time.time()
    data = getattr(i, "data", {}) or {}
    event = data["values"][0] if args == ["choose"] else (
        args[1] if args and args[0] == "people" else None
    )
    page = int(args[-1]) if args and args[0] in ("page", "people") else 0
    title = "Подтвердить явку" if action == "mark" else "Освободить от штрафов"
    view = d.ui.View(timeout=None)
    options = []
    if not event:
        prefix = action + ".page."
        target = action + ".choose"
        hint = "Выберите сбор"
        for key, e in sorted(b.s["events"].items(), key=lambda pair: pair[1]["start"], reverse=True):
            if e["closed"] or e["cancel"] or e["end"] <= now:
                continue
            if action == "mark" and e["start"] > now:
                continue
            date = datetime.fromtimestamp(e["start"], MSK).strftime("%d.%m %H:%M МСК")
            options.append(d.SelectOption(label=f"№{key} · {e['type']} · {date}"[:100],
                description=(e.get("reason") or "Без описания")[:100], value=str(key)))
        if not options:
            msg = ("Сейчас нет начавшихся сборов. Откройте панель во время сбора."
                   if action == "mark" else "Нет открытых сборов. Сначала создайте сбор.")
            return await private_window.respond(i, msg, ephemeral=True)
    else:
        e = b.s["events"].get(event)
        b.check(e and not e["closed"] and not e["cancel"] and e["end"] > now,
                "Сбор завершён или удалён. Выберите другой сбор.")
        prefix = f"{action}.people.{event}."
        target = f"{action}.save.{event}"
        hint = "Выберите участников"
        title += f" · №{event} · {e['type']}"
        for uid in e["invited"]:
            m = i.guild.get_member(int(uid))
            if not m or m.bot:
                continue
            done = marked(e, uid) if action == "mark" else uid in e["free"]
            label = ("✅ " if done else "") + m.display_name
            options.append(d.SelectOption(label=label[:100], value=uid,
                description=("Уже учтён · " if done else "") + "@" + str(getattr(m, "name", uid))[:65]))
        options.sort(key=lambda opt: opt.label.casefold())
        if not options:
            return await i.response.edit_message(content="В сборе нет доступных участников. Проверьте состав.", view=None)
        view.add_item(d.ui.Button(label="Другой сбор", custom_id=f"b7:{action}.page.0", row=1))
    total = (len(options)+24)//25
    page = max(0, min(page, total-1))
    batch = options[page*25:page*25+25]
    view.add_item(d.ui.Select(custom_id="b7:"+target, options=batch, row=0,
        placeholder=hint, max_values=len(batch) if event else 1))
    for pos, label in ((page-1,"Назад"), (page+1,"Далее")):
        if 0 <= pos < total:
            view.add_item(d.ui.Button(label=label, custom_id="b7:"+prefix+str(pos), row=1))
    text = f"**{title}** · {page+1}/{total}\n{hint}."
    if event:
        text += " Можно выбрать несколько человек. Выбор сразу сохраняется. ✅ — уже учтён."
    if args:
        return await i.response.edit_message(content=text, view=view)
    return await private_window.respond(i, text, view=view, ephemeral=True)
