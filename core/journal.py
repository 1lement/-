import render_budget
from . import mail
import logging
from ..cogs import cards as cards73
from ..core import access as permissions73
import re
import asyncio, sqlite3, time, io, hashlib, functools, json
from datetime import datetime
import discord as d
from discord.ext import tasks
from ..cogs import art as art
from ..cogs.greeting import greeting
from ..core.layout import channel, base, staff, admin, has
from ..core.engine import MSK, lvl
from ..core import window as private_window

groups = dict(
    discipline="Модерация штаба",
    security="Безопасность",
    join="Приветствия",
    leave="Прощания",
    members="Участники",
    voice="Голос",
    edit="Правки",
    delete="Удаления",
    roles="Роли",
    mod="Модерация",
    structure="Каналы и права",
    rooms="Приваты",
    money="Экономика",
    cup="Турниры",
    actions="Управление",
)
models = dict(
    discipline=2,
    security=5,
    voice=6,
    edit=8,
    delete=2,
    roles=3,
    mod=2,
    structure=5,
    rooms=0,
    money=7,
    cup=4,
    members=9,
    actions=1,
)
audit_titles = dict(
    channel_create="Создан канал",
    channel_delete="Удалён канал",
    channel_update="Изменён канал",
    role_create="Создана роль",
    role_update="Изменена роль",
    role_delete="Удалена роль",
    overwrite_create="Добавлены права",
    overwrite_update="Изменены права",
    overwrite_delete="Сняты права",
    member_move="Перемещение штабом",
    member_disconnect="Отключение штабом",
    kick="Исключение",
    ban="Блокировка",
    unban="Снятие блокировки",
    message_delete="Удаление модератором",
    message_bulk_delete="Массовое удаление",
    member_update="Изменение участника",
    guild_update="Настройки сервера",
    invite_create="Создано приглашение",
    invite_delete="Удалено приглашение",
    thread_create="Создана ветка",
    thread_delete="Удалена ветка",
    thread_update="Изменена ветка",
    message_pin="Сообщение закреплено",
    message_unpin="Сообщение откреплено",
    webhook_create="Создан вебхук",
    webhook_delete="Удалён вебхук",
    webhook_update="Изменён вебхук",
)


def stamp(t):
    return datetime.fromtimestamp(t, MSK).strftime("%d.%m.%Y  %H:%M:%S МСК")


def person(u):
    return f"{u.display_name}  ·  {u.id}"


def plain(s):
    return " ".join(str(s).split())[:4000]


def safe(s):
    return d.utils.escape_mentions(d.utils.escape_markdown(str(s)))


def deny(condition, msg):
    if condition:
        raise ValueError(msg)


def personal_mentions(member):
    return d.AllowedMentions(
        users=[d.Object(id=member.id)], everyone=False, roles=False, replied_user=False
    )


async def deliver(c, text, picture, mentions=None, view=None, compact=False):
    kw = dict(allowed_mentions=mentions or d.AllowedMentions.none(), view=view)
    if picture and c.permissions_for(c.guild.me).attach_files:
        try:
            return await c.send(
                None if compact else text,
                file=d.File(io.BytesIO(picture), filename="bunker.gif"),
                **kw,
            )
        except d.HTTPException as exc:
            if exc.status not in (400, 403, 413):
                raise
            logging.warning("GIF rejected %s", exc.status)
    return await c.send(text, **kw)


class Journal:
    def __init__(self, bot, db, buttons, path="data/journal.db"):
        self.bot, self.db, self.buttons = bot, db, buttons
        self.s = db.s
        self.flags = self.s.setdefault("logging72", {})
        self.sql = sqlite3.connect(path, isolation_level=None, timeout=5.0)
        self.sql.execute("PRAGMA busy_timeout=5000")
        self.sql.executescript(
            """create table if not exists records(id integer primary key autoincrement,t integer,title text,body text,uid integer);
  create table if not exists queue(id integer primary key autoincrement,t integer,cat text,title text,details text);
  create table if not exists messages(id integer primary key,t integer,uid text,body text);
  create index if not exists records_history on records(uid,id);
  create index if not exists records_expiration on records(t);
  create index if not exists messages_expiration on messages(t);
  create index if not exists queue_expiration on queue(t);"""
        )
        self.joined = {}
        self.sema = asyncio.Semaphore(2)
        self.error = ""
        self.checked = 0

    def enabled(self, k):
        return self.flags.get(k, True)

    def ours(self, gid):
        return gid == self.s.get("guild") and self.s.get("ready")

    def chan(self, g, name):
        return channel(g, self.s, name)

    def emit(self, cat, title, *lines):
        if self.s.get("logmode") == "minimal" and cat in ("voice", "rooms", "money"):
            return
        if not self.enabled(cat) or not self.s.get("ready"):
            return
        try:
            if cat in groups and self.s.get('guild') and self.sql.execute("SELECT 1 FROM sqlite_master WHERE name='ops8'").fetchone():
                self.sql.execute("INSERT INTO ops8(gid,ts,actor,action,result,sent) VALUES(?,?,?,?,?,1)",
                                 (self.s['guild'],int(time.time()),'бот',groups[cat],'Событие Discord',))
            self.sql.execute(
                "insert into queue(t,cat,title,details) values(?,?,?,?)",
                (
                    int(time.time()),
                    cat,
                    title,
                    json.dumps(
                        [
                            str(v).replace("\n", " ").replace("\r", " ")[:4200]
                            for v in lines
                        ],
                        ensure_ascii=False,
                    ),
                ),
            )
        except sqlite3.Error:
            logging.exception("Журнал: запись")

    def money(self, u, why, bp, xp, sc):
        if bp or sc or xp:
            self.emit(
                "money",
                "Начисление" if bp >= 0 and sc >= 0 else "Списание",
                f"Игрок  {u}",
                why,
                f"{bp:+} BP   {xp:+} XP   {sc:+} скрапа",
            )

    async def access(self, g):
        if self.s.get('safe_install'):
            return
        c = self.chan(g, "консоль")
        if not c or self.s.get("console74") == c.id:
            return
        ow = c.overwrites_for(g.default_role)
        ow.view_channel = True
        ow.send_messages = False
        ow.read_message_history = True
        await c.set_permissions(
            g.default_role, overwrite=ow, reason="БУНКЕР • приветствия для новичков"
        )
        self.s["console74"] = c.id
        self.db.save()

    def private(self, c):
        if not c:
            return False
        g = c.guild
        if c.permissions_for(g.default_role).view_channel:
            return False
        allowed = permissions73.all_ids(self.s,staff) | permissions73.external_ids(
            self.s
        )
        for target, ow in c.overwrites.items():
            if ow.view_channel and target.id not in allowed and target.id != g.me.id:
                if isinstance(target, d.Member) and has(self.s, target, staff):
                    continue
                return False
        return True

    async def welcome(self, g, m, leaving=False, test=False):
        options = self.s.get("web_greetings", {})
        if options.get("delay") and not test:
            await asyncio.sleep(options["delay"])
            if not leaving and not g.get_member(m.id):
                return
        c = g.get_channel(int(options["channel"])) if options.get("channel") else self.chan(g,"консоль")

        now = time.time()
        who = m.display_name
        extra = f"На сервере  {g.member_count or len(g.members)}"
        links = None
        if leaving:
            joined = getattr(m, "joined_at", None)
            days = (
                f"{int((now - joined.timestamp()) // 86400)} дн.    •    "
                if joined
                else ""
            )
            extra = (
                days
                + "Уровень "
                + str(lvl(self.s["users"].get(str(m.id), {}).get("xp", 0)))
            )
            text = f"До встречи, <@{m.id}>! Спасибо за время вместе."
        else:
            links = d.ui.View(timeout=None)
            for label, key in [
                ("Устав", "устав"),
                ("Вступить в клан", "вступить-в-клан"),
                ("Справочник", "справочник"),
            ]:
                target = self.chan(g, key)
                if target:
                    links.add_item(
                        d.ui.Button(
                            label=label,
                            url=f"https://discord.com/channels/{g.id}/{target.id}",
                        )
                    )
            text = f"<@{m.id}>, добро пожаловать в **БУНКЕР**!"
        template=self.s.get("plus",{}).get("farewell" if leaving else "welcome")
        if template:
            text=(template.replace("{user}",f"<@{m.id}>").replace("{mention}",f"<@{m.id}>")
                  .replace("{memberCount}",str(g.member_count or len(g.members))).replace("{server}",g.name))[:1980]
        if not options.get("links",True):
            links=None
        mentions = personal_mentions(m)
        if test:
            text = "**ТЕСТ** · " + text
        avatar = None
        pic = None
        if options.get("picture",True):
            async with self.sema:
                try:
                    avatar = await asyncio.wait_for(
                        m.display_avatar.replace(size=128, format="png").read(), 4
                    )
                except Exception:
                    logging.info("Аватар недоступен", exc_info=True)
                try:
                    pic = await render_budget.render(greeting, leaving, who, stamp(now), extra, avatar)
                except Exception:
                    logging.exception("Приветствие GIF")
        try:
            deny(not c, "Канал публикации не найден. Проверьте /setup.")
            sent=await deliver(c, text, pic, mentions, links)
            if options.get("delete"):
                asyncio.create_task(sent.delete(delay=options["delete"]))
            return sent
        finally:
            if test or (options.get("dm",True) and mail.enabled(self.s, m.id, "leave" if leaving else "join")):
                await mail.greeting(g, m, leaving, extra, links, test)

    async def member(self, g, m, leave=False):
        if not g or not self.ours(g.id) or m.bot:
            return
        self.emit(
            "members", "Покинул сервер" if leave else "Вступил на сервер", person(m)
        )
        if self.enabled("leave" if leave else "join"):
            try:
                if not leave:
                    await self.access(g)
            except Exception:
                logging.exception("Доступ новичков")
            try:
                if permissions73.enabled(self.s,"welcome"): await self.welcome(g, m, leave)
            except Exception as exc:
                logging.exception("Консоль")
                self.emit("actions", "Ошибка консоли", type(exc).__name__)

    def voice(self, m, b, a):
        if not self.ours(m.guild.id) or m.bot:
            return
        if b.channel != a.channel:
            now = time.time()
            start = self.joined.pop(m.id, None)
            lines = ["Участник  " + person(m)]
            if b.channel:
                lines.append(
                    "Откуда  " + b.channel.name + f" · {getattr(b.channel, 'id', 0)}"
                )
            if a.channel:
                self.joined[m.id] = now
                lines.append(
                    "Куда  " + a.channel.name + f" · {getattr(a.channel, 'id', 0)}"
                )
            if start:
                lines.append(
                    f"В прошлом канале  {int(now - start) // 60} мин {int(now - start) % 60} с"
                )
            self.emit(
                "voice",
                (
                    "Переход"
                    if b.channel and a.channel
                    else (
                        "Вход в голосовой канал"
                        if a.channel
                        else "Выход из голосового канала"
                    )
                ),
                *lines,
            )
        elif a.channel:
            for flag, title in [
                ("self_mute", "Микрофон выключен"),
                ("self_deaf", "Звук выключен"),
                ("self_stream", "Трансляция"),
                ("self_video", "Камера"),
                ("mute", "Серверный мут"),
                ("deaf", "Серверное отключение звука"),
            ]:
                if bool(getattr(b, flag, None)) != bool(getattr(a, flag, None)):
                    self.emit(
                        "voice",
                        title + (" • да" if getattr(a, flag, None) else " • нет"),
                        person(m),
                        a.channel.name,
                    )

    def allowed_chat(self, gid, cid):
        return self.ours(gid) and cid in [
            self.s["channels"].get(k) for k in ("общение", "медиа", "гостевое-общение")
        ]

    def remember(self, m):
        if (
            not m.guild
            or m.author.bot
            or not self.allowed_chat(m.guild.id, m.channel.id)
            or not (self.enabled("edit") or self.enabled("delete"))
        ):
            return
        self.sql.execute(
            "replace into messages values(?,?,?,?)",
            (
                m.id,
                int(time.time()),
                person(m.author),
                plain(m.content) or "[вложение]",
            ),
        )

    def changed(self, gid, cid, mid, cached, new=None):
        if mid in getattr(self, "clearing", {}):
            return
        if not self.allowed_chat(gid, cid) or (cached and cached.author.bot):
            return
        row = self.sql.execute(
            "select uid,body from messages where id=?", (mid,)
        ).fetchone()
        author, old = row or (
            (person(cached.author), plain(cached.content))
            if cached
            else ("неизвестен", "нет сохранённого текста")
        )
        lines = [
            "Автор  " + author,
            f"Канал  <#{cid}> · ID {mid}",
            "Отправлено " + stamp(d.utils.snowflake_time(mid).timestamp()),
        ]
        if new is None:
            self.sql.execute("delete from messages where id=?", (mid,))
            self.emit(
                "delete",
                "Сообщение удалено",
                *lines,
                "Текст  " + old,
                "Кто удалил  Discord не указал",
            )
        else:
            body = plain(new) or "[вложение]"
            if old == body:
                return
            if self.enabled("edit") or self.enabled("delete"):
                self.sql.execute(
                    "replace into messages values(?,?,?,?)",
                    (mid, int(time.time()), author, body),
                )
            self.emit(
                "edit", "Сообщение изменено", *lines, "Было  " + old, "Стало  " + body
            )

    def audit(self, e):
        if not self.ours(e.guild.id):
            return
        kind = e.action.name
        actor = f"Исполнитель  {getattr(e.user, 'display_name', None) or e.user or 'неизвестен'} · {e.user_id or 'неизвестен'}"
        target = getattr(e, "_target_id", None)
        who = f"Объект  {target or '—'}"
        if kind == "member_role_update":
            for delta, name in [(e.after, "Роль выдана"), (e.before, "Роль снята")]:
                for role in getattr(delta, "roles", []):
                    member = e.guild.get_member(target)
                    self.emit(
                        "roles",
                        name,
                        actor,
                        "Кому  " + (person(member) if member else str(target)),
                        f"Роль  {role.name} · {role.id}",
                    )
            return
        if kind.startswith(("channel_", "overwrite_", "thread_", "role_", "guild_")):
            cat = "structure"
        else:
            cat = "mod"
        if kind.startswith("role_"):
            cat = "roles"
        if kind.startswith("invite_"):
            who = "Приглашение"
        if kind.startswith("message_"):
            ch = getattr(e.extra, "channel", None)
            if ch and not self.allowed_chat(e.guild.id, ch.id):
                return
        obj = getattr(e, "target", None)
        if kind.startswith(("channel_", "overwrite_", "thread_")):
            who = f"Канал  #{getattr(obj, 'name', None) or getattr(e.before, 'name', None) or 'удалён'} · {target}"
        elif kind.startswith("role_"):
            who = f"Роль  {getattr(obj, 'name', None) or getattr(e.before, 'name', None) or 'удалена'} · {target}"
        elif getattr(obj, "display_name", None):
            who = "Участник  " + person(obj)
        details = []
        if kind.startswith("overwrite_"):
            extra = e.extra
            details.append(
                (
                    "Роль  "
                    if isinstance(extra, d.Role)
                    or getattr(extra, "type", None) is d.Role
                    else "Для  "
                )
                + (
                    getattr(extra, "name", None)
                    or str(getattr(extra, "id", "неизвестно"))
                )
            )
        if kind.startswith(("overwrite_", "role_")):
            details.extend(permissions73.changes(e))
        if kind.startswith("message_") and ch:
            details.append(f"Канал  <#{ch.id}>")
        labels = dict(
            name="Название",
            nick="Ник",
            slowmode_delay="Пауза",
            user_limit="Лимит",
            bitrate="Битрейт",
            timed_out_until="Тайм-аут",
            mute="Микрофон отключён",
            deaf="Звук отключён",
        )
        for key in (
            "name",
            "nick",
            "topic",
            "slowmode_delay",
            "user_limit",
            "bitrate",
            "timed_out_until",
            "mute",
            "deaf",
        ):
            if hasattr(e.after, key) or hasattr(e.before, key):
                if key == "topic":
                    details.append("Изменена тема канала")
                    continue
                details.append(
                    f"{labels.get(key, key)}  {getattr(e.before, key, '—')} → {getattr(e.after, key, '—')}"
                )
        if getattr(e.extra, "count", None):
            details.append("Количество  " + str(e.extra.count))
        self.emit(
            cat,
            audit_titles.get(kind, "Событие аудита • " + str(e.action.value)),
            actor,
            who,
            *details,
            f"Аудит Discord  {e.id}",
        )

    def action(self, i, k, args, x):
        if self.s.get("logmode") != "debug" and k in (
            "newcup",
            "cup",
            "idea",
            "report",
            "leave",
            "apply",
            "job",
            "approve",
            "deny",
            "interview",
            "accept",
            "refresh",
        ):
            return
        if (
            k.startswith("guest")
            or k == "record"
            or not i.guild
            or not self.ours(i.guild.id)
            or k
            in (
                "mystatus",
                "weekly",
                "mineweek",
                "attendance",
                "evdetail",
                "evfind",
                "evarchive",
                "anon",
                "answer",
                "journal",
                "me",
                "top",
                "table",
                "preview",
                "shop",
                "daily",
                "place",
                "log",
                "list",
                "formats",
                "rules",
                "archive",
                "cups",
                "calc",
                "quantity",
            )
        ):
            return
        if k == "cup" and args[1] not in ("join", "leave", "win", "abort"):
            return
        rooms = "rename limit toggle hide invite kick ban unban talk video transfer bit region delete".split()
        if (
            k in rooms
            or k.startswith("ai")
            or k
            in (
                "desk",
                "lookup",
                "security",
                "upgrade",
                "snapshot",
                "wipe",
                "wipeconfirm",
                "logmode",
                "clearok",
            )
            or k.startswith("md")
        ):
            return
        cat = "cup" if k in ("cup", "newcup") else "rooms" if k in rooms else "actions"
        title = {
            "extend": "Сбор продлён",
            "recall": "Повторный вызов",
            "newcup": "Турнир создан",
            "create": "Сбор создан",
            "alarm": "Антирейд",
            "vote": "Ответ на сбор",
            "adjust": "Корректировка BP",
            "mark": "Подтверждение явки",
            "exempt": "Освобождение",
            "stop": "Завершение сбора",
            "cancel": "Отмена сбора",
            "apply": "Подана заявка",
            "job": "Принят в клан",
            "approve": "Отпуск одобрен",
            "deny": "Обращение закрыто",
            "equip": "Стиль выбран",
            "leave": "Запрос отпуска",
            "rates": "Изменены тарифы",
            "refresh": "Панели обновлены",
            "rename": "Комната переименована",
            "limit": "Лимит комнаты",
            "toggle": "Доступ в комнату",
            "hide": "Видимость комнаты",
            "invite": "Приглашение в комнату",
            "kick": "Отключение от комнаты",
            "ban": "Блокировка в комнате",
            "unban": "Снятие блокировки",
            "talk": "Право голоса",
            "video": "Право на видео",
            "transfer": "Смена владельца",
            "bit": "Битрейт комнаты",
            "region": "Регион комнаты",
            "delete": "Удаление комнаты",
            "interview": "Начато собеседование",
            "idea": "Создано предложение",
            "report": "Жалоба на игрока",
        }.get(k, "Действие в панели")
        if k == "cup":
            title = {
                "win": "Результат матча",
                "join": "Запись на турнир",
                "leave": "Отмена участия",
                "abort": "Турнир отменён",
            }[args[1]]
        self.emit(
            cat,
            title,
            "Исполнитель  " + person(i.user),
            f"Канал  <#{i.channel_id}>",
            " ".join(args),
            " ".join(x[:2]) if k in ("adjust", "mark", "exempt", "rates") else "",
        )

    async def post(self, g, t, cat, title, lines, previous=None, extra=()):
        c = self.chan(
            g, {"discipline": "модерация", "security": "безопасность"}.get(cat, "логи")
        ) or self.chan(g, "логи")
        deny(
            not self.private(c),
            "Канал логов отсутствует или виден посторонним. Закройте доступ к нему для всех, кроме штаба и бота.",
        )
        uid = 0
        link = None
        rows = []
        for line in lines:
            if not line:
                continue
            if line.startswith(("Канал  ", "Куда  ", "Откуда  ")):
                match = re.search(r"<#(\d+)>| · (\d+)$", line)
                if match:
                    found = g.get_channel(int(match[1] or match[2]))
                    if found:
                        link = found
                        line = line.replace(
                            f"<#{found.id}>", "#" + getattr(found, "name", "канал")
                        )
            rows.append(line)
        if rows:
            match = re.search(r"(?<!\d)(\d{15,20})$", rows[0])
            if match:
                value = int(match[1])
                if value < 2**63 and g.get_member(value):
                    uid = value
                    if rows[0].startswith("Игрок  "):
                        rows[0] = "Игрок  " + person(g.get_member(uid))
        body = "\n".join(rows + list(extra))
        rid = self.sql.execute(
            "insert into records(t,title,body,uid) values(?,?,?,?)",
            (t, title, body, uid),
        ).lastrowid
        opts = [f"record.show.{rid}.0|Подробнее"]
        if uid:
            opts.extend(
                [f"record.profile.{rid}|Профиль", f"record.history.{rid}|История"]
            )
        view = self.buttons(*opts)
        if link and getattr(link, "jump_url", None):
            view.add_item(d.ui.Button(label="Перейти в канал", url=link.jump_url))
        text = f"**{safe(title)}** · {stamp(t)}\n" + safe(body)
        pic = None
        if c.permissions_for(g.me).attach_files:
            try:
                async with self.sema:
                    pic = await render_budget.render(
                        cards73.log,
                        (
                            sum(map(ord, title)) % 10
                            if cat == "actions"
                            else models[cat]
                        ),
                        cat,
                        title,
                        stamp(t),
                        rows,
                    )
            except Exception:
                logging.exception("GIF журнала")
        try:
            if previous:
                try:
                    return await c.get_partial_message(previous).edit(
                        content=None if pic else text[:1950],
                        attachments=(
                            [d.File(io.BytesIO(pic), filename="bunker.gif")]
                            if pic
                            else []
                        ),
                        view=view,
                    )
                except d.NotFound:
                    logging.info(
                        "Операция пропущена, используется резервный вариант",
                        exc_info=True,
                    )
            return await deliver(c, text[:1950], pic, view=view, compact=True)
        except Exception:
            self.sql.execute("delete from records where id=?", (rid,))
            raise

    async def record(self, i, args, reply):
        deny(
            not has(self.s, i.user, staff)
            or i.channel_id
            not in [
                self.s["channels"].get(n) for n in ("логи", "модерация", "безопасность")
            ],
            "Только для штаба в логах",
        )
        op, rid = args[:2]
        row = self.sql.execute(
            "select t,title,body,uid from records where id=?", (int(rid),)
        ).fetchone()
        deny(not row, "Срок хранения записи истёк.")
        t, title, body, uid = row
        if op == "profile":
            m = i.guild.get_member(uid)
            deny(not m, "Участник покинул сервер.")
            return await reply(
                i, person(m) + "\n" + " • ".join(r.name for r in m.roles[1:])
            )
        if op == "history":
            data = self.sql.execute(
                "select t,title from records where uid=? order by id desc limit 15",
                (uid,),
            ).fetchall()
            return await reply(
                i,
                "Последние события участника / исполнителя\n"
                + "\n".join(stamp(tm) + " · " + title for tm, title in data),
            )
        page = int(args[2])
        full = safe(body)
        btn = [
            f"record.show.{rid}.{p}|{label}"
            for p, label in [(page - 1, "Назад"), (page + 1, "Дальше")]
            if 0 <= p * 1700 < len(full)
        ]
        return await reply(
            i,
            f"**{title}** · {stamp(t)}\n" + full[page * 1700 : (page + 1) * 1700],
            btn,
        )

    @tasks.loop(seconds=1)
    async def worker(self):
        g = self.bot.get_guild(self.s["guild"])
        if not g or not self.bot.is_ready() or not self.ours(g.id):
            return
        try:
            now = time.time()
            if now - self.checked >= 3600:
                self.sql.execute("delete from messages where t<?", (now - 30 * 86400,))
                self.sql.execute("delete from records where t<?", (now - 30 * 86400,))
                self.sql.execute("delete from queue where t<?", (now - 30 * 86400,))
                self.checked = now
            rows = self.sql.execute(
                "select id,t,cat,title,details from queue order by id limit 12"
            ).fetchall()
            if not rows:
                return
            idx, t, cat, title, raw = rows[0]
            batch = [rows[0]]
            for r in rows[1:]:
                if (
                    cat != "money"
                    or r[2:4] != (cat, title)
                    or r[1] - t > 20
                    or sum(len(a[4]) for a in batch) + len(r[4]) > 1100
                ):
                    break
                batch.append(r)
            lines = json.loads(raw)
            if len(batch) > 1:
                title += f" ×{len(batch)}"
                lines = [
                    stamp(r[1])[12:20] + "  " + " • ".join(json.loads(r[4]))
                    for r in batch
                ]
            if self.enabled(cat):
                await self.post(g, t, cat, title, lines)
            self.sql.execute("delete from queue where id<=?", (batch[-1][0],))
            self.error = ""
        except Exception as exc:
            self.error = str(exc)[:180]
            logging.exception("Доставка логов")
            await asyncio.sleep(15)

    def report(self, g):
        lines = ["БУНКЕР • Диагностика"]
        for name in ["консоль", "вступить-в-клан", "логи"]:
            c = self.chan(g, name)
            if not c:
                lines.append(name + " — нет канала, выполните /setup")
                continue
            p = c.permissions_for(g.me)
            missing = [
                k
                for k in (
                    "view_channel",
                    "send_messages",
                    "attach_files",
                    "read_message_history",
                )
                if not getattr(p, k)
            ]
            lines.append(
                f"{c.mention} · "
                + ("нет прав " + ", ".join(missing) if missing else "доступ есть")
            )
            if name != "логи":
                lines.append(
                    "Виден новичкам — "
                    + (
                        "да"
                        if c.permissions_for(g.default_role).view_channel
                        else "нет"
                    )
                )
            else:
                lines.append(
                    "Только штаб — " + ("да" if self.private(c) else "проверьте права")
                )
        lines.append(
            "Аудит Discord — "
            + ("да" if g.me.guild_permissions.view_audit_log else "нет доступа")
        )
        lines.append(
            f"Очередь журнала — {self.sql.execute('select count(*) from queue').fetchone()[0]}"
        )
        if self.s.get("guest73"):
            from ..cogs.guests import exempt

            role = g.get_role(self.s["roles"]["Гость"])
            if role:
                leaks = [
                    c.name
                    for c in g.channels
                    if not exempt(self.s, c) and c.permissions_for(role).view_channel
                ]
                lines.append(
                    "Гостевая зона — "
                    + (
                        "проверьте /setup: " + ", ".join(leaks[:4])
                        if leaks
                        else "изолирована"
                    )
                )
            else:
                lines.append("Нет роли Гость. Повторите /setup.")
        if self.error:
            lines.append("Последняя ошибка — " + self.error)
        return "\n".join(lines)

    async def menu(self, i, args, levelcard):
        g = i.guild
        deny(not has(self.s, i.user, staff), "Только для штаба")
        op = args[0] if args else "menu"
        if op == "toggle":
            deny(
                not admin(i.user) or args[1] not in groups,
                "Изменять настройки может администратор.",
            )
            k = args[1]
            self.flags[k] = not self.enabled(k)
            self.db.save()
            if not self.enabled(k):
                self.sql.execute("delete from queue where cat=?", (k,))
            if not self.enabled("edit") and not self.enabled("delete"):
                self.sql.execute("delete from messages")
        elif op == "log":
            await self.post(
                g, int(time.time()), "actions", "Проверка логирования", [person(i.user)]
            )
        elif op in ("hello", "bye"):
            await self.welcome(g, i.user, op == "bye", True)
        elif op == "level":
            q = dict(u=str(i.user.id), n=25, rank=4, xp=2, prize=625)
            pic = await render_budget.render(art.render, *levelcard(g, q), winter=True)
            await deliver(
                self.chan(g, "консоль"),
                f"**ТЕСТ** · <@{i.user.id}> · Уровень 24 → 25 · Без начислений",
                pic,
                mentions=personal_mentions(i.user),
            )
            await mail.level(g, i.user, levelcard(g, q), True)
        return self.report(g), [
            f"journal.toggle.{k}|{'🟢' if self.enabled(k) else '⚫'} {name}"
            for k, name in groups.items()
        ] + [
            "journal.log|Проверить логирование",
            "journal.hello|Тест приветствия",
            "journal.bye|Тест прощания",
            "journal.level|Тест уровня",
            "journal.check|Диагностика прав",
            "journal.export|Выгрузить TXT",
        ]

    async def export_text(self, i):
        deny(i.guild.id != self.s.get("guild") or not permissions73.privileged(self.s, i.user),
             "Доступно руководителю или техническому администратору своего сервера")
        rows = self.sql.execute(
            "SELECT ts,actor,action,result FROM ops8 WHERE gid=? ORDER BY id DESC LIMIT 200",
            (i.guild.id,),
        ).fetchall()
        lines = [f"BUNKER LOG · {i.guild.name} · последние {len(rows)} событий", ""]
        for ts, actor, action, result in reversed(rows):
            lines.append(f"{datetime.fromtimestamp(ts, MSK):%d.%m.%Y %H:%M} · {actor} · {action}")
            if result:
                lines.append("  " + str(result).replace("\n", "\n  "))
        data = ("\n".join(lines) + "\n").encode("utf-8")
        return await private_window.follow(i, "Текстовый журнал BUNKER готов.", ephemeral=True,
            file=d.File(io.BytesIO(data), filename=f"bunker-log-{i.guild.id}.txt"))
