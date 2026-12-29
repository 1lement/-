from ..core import window as private_window
import portal

"""Non-destructive checks, safe snapshots and operations journal."""

import asyncio, logging, time, sqlite3, zipfile, tempfile, os
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import discord as d
from ..core import access as ac
from ..core import layout as l
from ..cogs import guests as guest

COLORS = {"ok": 0x31C783, "warn": 0xE2AB32, "error": 0xE75555, "info": 0x459AEF}
ICONS = {"ok": "✅", "warn": "⚠️", "error": "❌", "info": "ℹ️"}


def embed(title, body, kind="info"):
    return l.panel(title, body, kind)


def index():
    return {
        "roles": l.base + l.jobs + ["Гость"],
        "cats": list(l.layout) + [guest.ZONE],
        "channels": [n for items in l.layout.values() for n in items.split()]
        + [guest.CHAT, guest.VOICE],
    }


def channeltype(group, name):
    if group == "cats":
        return d.ChannelType.category
    if name == "справочник":
        return d.ChannelType.forum
    if name[0].isupper():
        return d.ChannelType.voice
    return d.ChannelType.text


def get(g, group, uid):
    return g.get_role(uid) if group == "roles" else g.get_channel(uid)


def candidates(g, s):
    changes = []
    issues = []
    cats = dict(s["cats"])
    # Older builds used «Мейн стак» for the core and «Основа» for recruits.
    # Never infer the meaning of an ambiguous old label without another signal.
    titles = {r.name for r in g.roles if not r.managed and r != g.default_role}
    modern = "◆ 〡 Мейн стак" in titles
    legacy = "◆ 〡 Рекрут" in titles
    for group in ("roles", "cats", "channels"):
        for name in index()[group]:
            old = s[group].get(name)
            if old and get(g, group, old):
                continue
            if group == "roles":
                if s.get("role_links",{}).get(name) or name in s.get("role_attention",[]):
                    issues.append(name + " (выберите роль выдачи вручную)")
                    continue
                matches = [
                    r
                    for r in g.roles
                    if r.name
                    in (
                        l.title_role(name),
                        "◆ 〡 " + name,
                        "◆ 〡 Основной состав" if name == "Основа" else "◆ 〡 " + name,
                        "◆ 〡 Мейн стак" if name == "Основа" else "◆ 〡 Основа" if name == "Рекрут" else l.title_role(name),
                    )
                    and not r.managed
                    and r != g.default_role
                ]
                if name in ("Основа", "Рекрут"):
                    # A lone ambiguous label requires manual confirmation.
                    target = "Рекрут" if modern and not legacy else "Основа" if legacy and not modern else None
                    if name != target:
                        matches = [r for r in matches if r.name != "◆ 〡 Основа"]
            elif group == "cats":
                matches = [
                    c for c in g.categories if c.name.split("━━━")[-1].strip() == name
                ]
            else:
                parent = (
                    guest.ZONE
                    if name in (guest.CHAT, guest.VOICE)
                    else next(k for k, v in l.layout.items() if name in v.split())
                )
                title = {guest.CHAT: "общение", guest.VOICE: "Создать"}.get(name, name)
                matches = [
                    c
                    for c in g.channels
                    if c.name.split("・")[-1] == title
                    and c.type == channeltype(group, name)
                    and c.category_id
                    and c.category_id == cats.get(parent)
                ]
            if group=="roles":
                used=ac.all_ids(s,set(s.get("role_links",{}))) | ac.external_ids(s)
                matches=[candidate for candidate in matches if candidate.id not in used]
            if len(matches) == 1 and matches[0].id not in s[group].values():
                obj = matches[0]
                changes.append((group, name, obj.id))
                if group == "cats":
                    cats[name] = obj.id
            else:
                issues.append(name + (" (несколько совпадений)" if matches else ""))
    return changes, issues


def writable(conn):
    if conn.in_transaction:
        return False
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS _probe8(v INTEGER)")
        conn.execute("INSERT INTO _probe8 VALUES(1)")
        conn.rollback()
        return True
    except sqlite3.Error:
        if conn.in_transaction:
            conn.rollback()
        return False


def inspect(b, g):
    from bunker_diagnostics import report
    s = b.s
    out = report(b,g)

    def test(name, ok, solution):
        out.append(("✅ " if ok else "❌ ") + name + ("" if ok else "\n→ " + solution))

    test(
        "Владелец Discord-сервера",
        bool(g.owner_id and g.get_member(g.owner_id)),
        "Включите Server Members Intent и проверьте доступность владельца.",
    )
    out.append(
        "ℹ️ Steam · "
        + ("ключ задан" if portal.read(g.id) else "ручные часы • /settings → Steam")
    )
    from ..cogs import vault
    out.append("ℹ️ Сейф · " + vault.status(s, g.id))
    msg = ac.binding(s, g)
    test("Привязка сервера", not msg, msg)
    if not msg:
        for key in s.get("role_attention",[]):
            out.append("⚠️ Удалена привязка · "+l.display.get(key,key)+" · проверьте роль для выдачи")
        for rid in s.get("missing_role_ids",[]):
            out.append("⚠️ Роль не найдена · "+str(rid))
        out.extend("⚠️ "+warning for warning in s.get("access_warnings",[])[:10])
        for group, label in [
            ("roles", "Роли"),
            ("cats", "Категории"),
            ("channels", "Каналы"),
        ]:
            missing = []
            keys = index()[group] + list(s[group])
            if s.get('safe_install'):
                from bunker_installation import structure, REQUIRED
                sections=set(s.get('installation_sections',[])) & REQUIRED.keys()
                chosen=structure(l.layout,sections)
                keys=({'roles':list(s['roles']), 'cats':list(chosen), 'channels':[n for names in chosen.values() for n in names.split()]}[group]
                      if s.get('installation_mode')!='bindselect' else [])
                keys += [name for section in sections for name in REQUIRED[section].get(group,())]
                if 'COMMUNITY' not in g.features:
                    keys=[n for n in keys if n!='справочник']
            for n in dict.fromkeys(keys):
                obj = get(g, group, s[group].get(n, 0))
                if not obj or (group != "roles" and obj.type != channeltype(group, n)):
                    missing.append(n)
            test(
                label,
                not missing,
                "В /settings выберите нужные объекты — " + ", ".join(missing),
            )
        bad = [
            n
            for n, uid in s["roles"].items()
            if (r := g.get_role(uid)) and (r.managed or r >= g.me.top_role)
        ]
        test(
            "Иерархия",
            not bad,
            "Поднимите роль бота выше управляемых ролей — " + ", ".join(bad),
        )
        for key in (
            "Создать",
            guest.VOICE,
            "сборы",
            "консоль",
            "тикеты",
            "очередь",
            "турниры",
            "управление",
            "логи",
            "рейтинг",
            "вступить-в-клан",
            "безопасность",
        ):
            c = l.channel(g, s, key)
            if not c:
                continue
            perms = c.permissions_for(g.me)
            required = (
                ["view_channel", "connect", "move_members"]
                if key in ("Создать", guest.VOICE)
                else [
                    "view_channel",
                    "send_messages",
                    "attach_files",
                    "read_message_history",
                ]
            )
            missing = [p for p in required if not getattr(perms, p)]
            if missing:
                test(key, False, "Разрешите в канале " + ", ".join(missing))
        for n in ("ПРИВАТЫ", guest.ZONE):
            c = g.get_channel(s["cats"].get(n, 0))
            if c:
                p = c.permissions_for(g.me)
                test(
                    "Создание в " + n,
                    p.manage_channels and p.manage_roles,
                    "Разрешите управление каналами и ролями в категории.",
                )
        if not s.get('safe_install') or l.channel(g,s,'логи'):
            test("Доступ к журналу", b.journal.private(l.channel(g, s, "логи")),
                "Закройте журнал для посторонних и проверьте роли штаба.")
        test(
            "Обслуживание завершено",
            s.get("ready") and not b.busy and not s.get("pending04") and not s.get("module_pending"),
            "Сверьте /repair и план установки. Не запускайте сброс.",
        )
    else:
        out.append("⚠️ Проверка ID ролей и каналов отложена до привязки.")
    optional={"manage_webhooks":{"tickets","wipe_center"},"move_members":{"voice","guests"},
              "view_audit_log":{"security"},"manage_messages":{"moderation","tickets","cups"},
              "moderate_members":{"moderation"},"kick_members":{"moderation"},"ban_members":{"moderation"}}
    for attr, name in [
        ("manage_webhooks", "Управлять вебхуками поддержки и вайпов"),
        ("manage_roles", "Управлять ролями"),
        ("manage_channels", "Управлять каналами"),
        ("manage_messages", "Управлять сообщениями"),
        ("move_members", "Перемещать участников"),
        ("view_audit_log", "Просматривать журнал аудита"),
        ("moderate_members", "Модерировать участников"),
        ("kick_members", "Выгонять участников"),
        ("ban_members", "Блокировать участников"),
    ]:
        if s.get("safe_install") and attr in optional and not optional[attr].intersection(s.get("installation_sections",())):
            continue
        test(
            name,
            getattr(g.me.guild_permissions, attr, False),
            "Настройки сервера → Роли → роль бота → включите «" + name + "».",
        )
    if not s.get('safe_install'):
        test("Сообщество для форума", "COMMUNITY" in g.features,
             "Включите режим сообщества в настройках сервера.")
    for name in ("members", "message_content", "voice_states", "moderation", "guilds"):
        test(
            "Запрошен Intent " + name,
            getattr(b.bot.intents, name, False),
            "Проверьте Intents приложения, включите Members и Message Content в Developer Portal и перезапустите бота.",
        )
    flags = getattr(b.bot, "application_flags", None)
    if flags:
        for n, title in [
            ("gateway_guild_members", "Server Members"),
            ("gateway_message_content", "Message Content"),
        ]:
            test(
                "Флаг приложения " + title,
                getattr(flags, n, False) or getattr(flags, n + "_limited", False),
                "Developer Portal → Bot → Privileged Gateway Intents → "
                + title
                + ". Перезапустите процесс.",
            )
    else:
        out.append(
            "⚠️ Состояние Portal недоступно. Проверьте Server Members и Message Content вручную."
        )
    for tag, conn in [("Основная база", b.db.db), ("Журнал", b.journal.sql)]:
        test(
            tag + " · пробная запись с откатом",
            writable(conn),
            "Закройте вторую копию, проверьте свободное место и доступ к data.",
        )
    return out


async def pages(i, title, rows):
    chunks = [""]
    for row in rows:
        if len(chunks[-1]) + len(row) > 1750:
            chunks.append("")
        chunks[-1] += row + "\n"
    for n, body in enumerate(chunks):
        await private_window.follow(i,
            ephemeral=True,
            embed=embed(
                f"{title} · {n + 1}/{len(chunks)}",
                body,
                "error" if "❌" in body else "warn" if "⚠️" in body else "ok",
            ),
        )


last = {}


def log(b, g, actor, action, result):
    if not g:
        return
    try:
        b.journal.sql.execute(
            "INSERT INTO ops8(gid,ts,actor,action,result) VALUES(?,?,?,?,?)",
            (g.id, int(time.time()), str(actor), action[:95], str(result)[:350]),
        )
    except Exception:
        logging.exception("Журнал штаба · %s %s %s", actor, action, result)


def init(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS ops8(id INTEGER PRIMARY KEY,gid INTEGER,ts INTEGER,actor TEXT,action TEXT,result TEXT,sent INTEGER DEFAULT 0)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS delivery8 ON ops8(gid,sent,id)")
    conn.execute("CREATE INDEX IF NOT EXISTS history11 ON ops8(gid,ts DESC)")


async def alert(b, g, fn, reason, fix):
    if not g or g.id!=b.s.get('guild'):
        return
    # Keep diagnostic events queryable without adding them to Discord delivery.
    from bunker_service import safe
    try:
        b.journal.sql.execute(
            "INSERT INTO ops8(gid,ts,actor,action,result,sent) VALUES(?,?,?,?,?,1)",
            (g.id,int(time.time()),"бот","Диагностика · "+safe(fn),safe(reason)+" · "+safe(fix)))
    except sqlite3.Error:
        logging.exception("Ошибка записи диагностики %s",g.id)


async def flush(b, g):
    if not b.journal.private(l.channel(g, b.s, "логи")):
        return
    rows = b.journal.sql.execute(
        "SELECT id,ts,actor,action,result FROM ops8 WHERE gid=? AND sent=0 ORDER BY id LIMIT 15",
        (g.id,),
    ).fetchall()
    for rid, ts, actor, act, res in rows:
        if res not in ("запрос команды", "обработчик завершён", "запрос обработан"):
            m = g.get_member(int(actor)) if actor.isdecimal() else None
            await b.journal.post(
                g,
                ts,
                "actions",
                act,
                [
                    f"Исполнитель  {getattr(m, 'display_name', 'БУНКЕР' if not actor.isdecimal() else 'Участник')} · {actor}",
                    *res.splitlines(),
                    f"Операция  №{rid}",
                ],
            )
        b.journal.sql.execute("UPDATE ops8 SET sent=1 WHERE id=?", (rid,))


backup_lock = asyncio.Lock()


def snapshot(folder, root):
    root.mkdir(exist_ok=True, parents=True)
    name = datetime.now(timezone.utc).strftime("Bunker-%Y%m%d-%H%M%S-%f.zip")
    with tempfile.TemporaryDirectory(dir=root) as td:
        tmp = Path(td)
        with zipfile.ZipFile(tmp / name, "w", zipfile.ZIP_DEFLATED) as z:
            for n in ("bunker7.db", "journal.db"):
                source = (folder / n).resolve()
                deadline = time.monotonic() + 45

                def progress(status, left, total):
                    if time.monotonic() > deadline:
                        raise TimeoutError("Снимок не завершён")

                with (
                    closing(
                        sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
                    ) as src,
                    closing(sqlite3.connect(tmp / n)) as dest,
                ):
                    src.backup(dest, pages=128, progress=progress)
                    if dest.execute("pragma quick_check").fetchone() != ("ok",):
                        raise ValueError(
                            "Копия не прошла проверку. Сохраните data отдельно."
                        )
                if n=='bunker7.db':
                    import json
                    with closing(sqlite3.connect(tmp/n)) as check:
                        gid=json.loads(check.execute('SELECT value FROM bunker7 WHERE id=1').fetchone()[0])['guild']
                else:
                    from restore11 import mark
                    mark(tmp/n,gid)
                z.write(tmp / n, n)
        with zipfile.ZipFile(tmp / name) as z:
            if z.testzip():
                raise ValueError("Архив повреждён. Проверьте диск.")
        os.replace(tmp / name, root / name)
    return root / name


async def backup(b, g, recipient, automatic=False):
    if backup_lock.locked():
        raise ValueError("Резервная копия уже создаётся. Дождитесь окончания.")
    async with backup_lock:
        b.db.save()
        folder = getattr(b, "folder", Path("data"))
        dest = folder / ("auto8" if automatic else "exports8")
        path = await asyncio.to_thread(snapshot, folder, dest)
        if automatic:
            b.s["snapshot8"] = int(time.time())
            b.db.save()
            keep=b.s.get('keep11',7)
            for old in sorted(dest.glob("Bunker-*.zip"))[:-keep]:
                old.unlink(missing_ok=True)
        status = "Копия проверена и сохранена в " + str(path)
        if recipient and path.stat().st_size <= 9 * 1024 * 1024:
            try:
                with path.open("rb") as stream:
                    await recipient.send(
                        "БУНКЕР · приватный архив баз. Не пересылайте его другим людям.",
                        file=d.File(stream, filename=path.name),
                    )
                return status + ". Файл отправлен в ЛС."
            except d.HTTPException:
                logging.exception("Закрыты ЛС получателя")
        return (
            status + ". Файл остался локально. Проверьте ЛС и размер архива (до 9 МиБ)."
        )


async def watch(b, g):
    try:
        await flush(b, g)
    except Exception:
        logging.exception("Очередь штаба")
    if time.time() - b.s.get("snapshot8", 0) >= b.s.get('hours11',24)*3600:
        status = await backup(b, g, None, True)
        log(b, g, "бот", "Резервная копия", status)
    errors = [x for x in inspect(b, g) if x.startswith("❌")]
    if errors:
        await alert(
            b, g, "Проверка сервера", errors[0], "Откройте /diag для полного списка."
        )
