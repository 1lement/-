"""One Discord gateway. Isolated application state, command registry and SQL per guild."""

import asyncio, copy, importlib, json, logging, os, sqlite3, sys, types
from pathlib import Path
import discord as d
import portal
import bunker_access as licenses

ROOT = Path(__file__).resolve().parents[1]


def package(key):
    name = "clan_" + str(key)
    if name not in sys.modules:
        pkg = types.ModuleType(name)
        pkg.__path__ = [str(ROOT)]
        pkg.__package__ = name
        sys.modules[name] = pkg
        if "_bunker_art" in sys.modules:
            sys.modules[name + ".cogs.art"] = sys.modules["_bunker_art"]
        else:
            sys.modules["_bunker_art"] = importlib.import_module(name + ".cogs.art")
    return importlib.import_module(name + ".cogs.runtime")


def storage(gid):
    legacy = Path("data/bunker7.db")
    if legacy.is_file():
        con = sqlite3.connect(legacy.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM bunker7 WHERE id=1").fetchone()
            if row and json.loads(row[0]).get("guild") == gid:
                return legacy.parent
        finally:
            con.close()
    return Path("data/servers") / str(gid)


class Facade:
    def __init__(self, parent, g):
        self.parent = parent
        self.guilds = [g]
        self.events = {}

    def __getattr__(self, key):
        return getattr(self.parent, key)

    def event(self, fn):
        self.events[fn.__name__] = fn
        return fn

    def get_guild(self, gid):
        return self.parent.get_guild(gid) if gid == self.guilds[0].id else None

    def get_channel(self, cid):
        return self.guilds[0].get_channel(cid)


class Gateway(d.Client):
    def __init__(self):
        intents = d.Intents.default()
        intents.members = True
        intents.presences = os.getenv("SHOW_STAFF_ONLINE") == "1"
        intents.message_content = True
        intents.moderation = True
        super().__init__(
            intents=intents,
            allowed_mentions=d.AllowedMentions.none(),
            activity=d.Game("Клановый бот для RUST"),
        )
        self.tree = d.app_commands.CommandTree(self)
        self.apps = {}
        self.gates = {}
        self.initialize = asyncio.Semaphore(1)

        async def call(i):
            if i.guild:
                if not licenses.allowed(i.guild.id):
                    return await i.response.send_message("Доступ временно закрыт. Свяжитесь с 1lement.",ephemeral=True)
                setup = i.type == d.InteractionType.application_command and (i.data or {}).get("name") in ("setup","reinstall")
                if setup:
                    await i.response.defer(ephemeral=True, thinking=True)
                try:
                    app = await self.ensure(i.guild)
                except Exception:
                    if not setup:
                        raise
                    logging.exception("Запуск мастера %s", i.guild.id)
                    return await i.followup.send("Не удалось запустить мастер. Проверьте доступ бота и повторите /setup.", ephemeral=True)
                if i.type==d.InteractionType.application_command:
                    licenses.refresh_expired(app,i.guild.id)
                    licenses.command()
                await type(self.tree)._call(app.tree, i)

        self.tree._call = call

    def mount(self, g, folder):
        b = package(g.id)
        view = Facade(self, g)
        tree = copy.copy(self.tree)
        tree._global_commands = {}
        tree._guild_commands = {}
        tree._context_menus = {}
        b.init(folder, view, tree)
        b.access8.owner = g.owner_id
        if b.s.get("guild") not in (0, g.id):
            raise ValueError(
                "ID базы и сервера различаются. Проверьте папку data/servers."
            )
        b.config = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        b.register()
        migration = importlib.import_module("clan_" + str(g.id) + ".migrate")
        migration.upgrade(b, b.config["schema"])
        from bunker_installation import migrate_selection, recover_operations
        migrate_selection(b.s)
        interrupted = recover_operations(b.s)
        if b.s.get("guild") or interrupted:
            b.db.save()
        for command in list(tree.get_commands()):
            if not b.community.enabled(b, command.name):
                tree.remove_command(
                    command.name,
                    type=command.type
                    if hasattr(command, "type")
                    else d.AppCommandType.chat_input,
                )
        self.apps[g.id] = b
        return b

    async def ensure(self, g):
        if not licenses.allowed(g.id):
            raise PermissionError("Сервер не активирован")
        async with self.gates.setdefault(g.id, asyncio.Lock()):
            if g.id in self.apps:
                return self.apps[g.id]
            async with self.initialize:
                b = self.mount(g, storage(g.id))
                b.access8.blocked=set(licenses.plan(g.id)["disabled"])
                try:
                    import bunker_setup
                    await bunker_setup.bootstrap(b,g)
                    await b.bot.events["on_ready"]()
                except Exception:
                    logging.exception("Запуск сервера %s", g.id)
                    await self.detach(g.id)
                    raise
                # Автоматически добавляем активный сервер в топ кланов
                try:
                    licenses.clan_auto_add(self, g.id, g.name, g.member_count)
                except Exception:
                    logging.exception("Не удалось добавить сервер %s в топ кланов", g.id)
                return b

    async def daily_snapshot(self):
        from .preflight import snapshot

        while True:
            await asyncio.sleep(86400)
            try:
                await asyncio.to_thread(snapshot)
            except Exception:
                logging.exception("Ежедневная копия")

    async def on_ready(self):
        licenses.initialize(self)
        licenses.mark_connections(self.guilds)
        if not hasattr(self,"studio_task") or self.studio_task.done():
            import bunker_studio
            self.studio_task=asyncio.create_task(bunker_studio.worker(self))
        await portal.start(self)
        print("БУНКЕР • подключение BASIC")
        if not hasattr(self, "console"):

            async def beat():
                while not self.is_closed():
                    Path("data/pulse").touch()
                    await asyncio.sleep(4)

            self.beat = asyncio.create_task(beat())
            self.snapshot = asyncio.create_task(self.daily_snapshot())
            from .console import start

            self.console = None if portal.pc_mode else asyncio.create_task(start(self))
        await asyncio.gather(*(self.load(g) for g in self.guilds))
        if not hasattr(self,"license_task") or self.license_task.done():
            self.license_task=asyncio.create_task(licenses.reconcile(self))
        for g in self.guilds:
            if g.id in self.apps:
                self.apps[g.id].bot.guilds = [g]

    async def load(self, g):
        if not licenses.allowed(g.id):
            return
        try:
            await self.ensure(g)
        except Exception:
            licenses.log("Ошибка запуска сервера · "+str(g.id))
            logging.exception("Сервер %s недоступен", g.id)

    async def on_guild_join(self, g):
        licenses.activate_basic(g)
        licenses.mark_connections([g])
        await self.load(g)
        if g.owner and g.id in self.apps and not self.apps[g.id].s.get("ready"):
            try:
                await g.owner.send(
                    f"БУНКЕР • {g.name}\nПереместите роль бота выше управляемых ролей. Введите /setup на своём сервере для начала установки.",
                    allowed_mentions=d.AllowedMentions.none(),
                )
            except d.HTTPException:
                logging.info("Владелец отключил ЛС")

    async def on_guild_remove(self, g):
        licenses._voice_samples.pop(str(g.id),None)
        async with self.gates.setdefault(g.id, asyncio.Lock()):
            await self.detach(g.id)

    async def on_interaction(self,i):
        cid=(i.data or {}).get("custom_id","")
        if not cid.startswith("bdev:"):
            return
        if not licenses.dev() or str(i.user.id)!=licenses.dev() or i.guild_id is not None:
            await i.response.send_message("Доступ запрещён.",ephemeral=True)
            return
        import re
        from aiohttp import web
        match=re.fullmatch(r"bdev:decide:([0-9]{15,20}):(30|60|90|180|365|0|reject)",cid)
        if not match:
            await i.response.send_message("Неверное решение.",ephemeral=True)
            return
        gid,preset=match.groups()
        try:
            result=licenses.dm_decide(self,i.user.id,gid,preset,getattr(i.message,"id",None))
        except web.HTTPException as exc:
            await i.response.send_message(exc.text,ephemeral=True)
            return
        embed=i.message.embeds[0].copy() if i.message and i.message.embeds else d.Embed(title="Заявка BUNKER")
        decision="Отклонено" if preset=="reject" else "BUNKER Basic · "+licenses.ACCESS_PRESETS[preset]
        embed.colour=0xDC2626 if preset=="reject" else 0x65A30D
        embed.set_footer(text=decision)
        await i.response.edit_message(embed=embed,view=None)

    async def detach(self, gid):
        portal.revoke(gid)
        b = self.apps.pop(gid, None)
        if not b:
            return
        tasks = list(b.mail.jobs.values())
        for task in tasks:
            task.cancel()
        for loop in (
            b.tick,
            b.update,
            b.arena_loop,
            b.services74,
            b.supervision,
            b.journal.worker,
        ):
            if loop.is_running():
                tasks.append(loop.get_task())
                loop.cancel()
        if b.bunker.job:
            b.bunker.job.cancel()
            tasks.append(b.bunker.job)
        await asyncio.gather(*tasks, return_exceptions=True)
        if b.steam_login.runner:
            await b.steam_login.runner.cleanup()
        b.db.save()
        b.journal.sql.close()
        b.db.db.close()
        for key in list(sys.modules):
            if key.startswith("clan_" + str(gid) + "."):
                sys.modules.pop(key, None)

    async def forward(self, event, *args):
        obj = args[0]
        gid = getattr(obj, "guild_id", None) or getattr(
            getattr(obj, "guild", None), "id", None
        )
        b = self.apps.get(gid)
        if b and event == "on_guild_role_update" and args[0].permissions != args[1].permissions:
            b.access8.refresh(b, args[1].guild)
        if not gid and event == "on_interaction":
            data = obj.data or {}
            cid = data.get("custom_id", "").split(":")[-1].split(".")
            if len(cid) < 2:
                return
            bucket = "cases" if cid[0] == "answer" else "discipline"
            possible = [
                app
                for app in self.apps.values()
                if str(
                    app.s.get(bucket, {})
                    .get(cid[1], {})
                    .get("u" if bucket == "cases" else "uid")
                )
                == str(obj.user.id)
            ]
            if cid[0] == "onboarding" and len(cid) == 3 and cid[2].isdecimal():
                possible = [app for gid, app in self.apps.items() if gid == int(cid[2])]
            if cid[0] == "supportdm" and len(cid) == 4 and cid[1].isdecimal():
                possible = [app for gid, app in self.apps.items() if gid == int(cid[1])]
            if len(possible) != 1:
                return await obj.response.send_message(
                    "Не удалось определить сервер. Откройте обращение на сервере клана.",
                    ephemeral=True,
                )
            b = possible[0]
        if b and licenses.allowed(b.bot.guilds[0].id) and event in b.bot.events:
            try:
                if event=="on_interaction":
                    licenses.refresh_expired(b,b.bot.guilds[0].id)
                await b.bot.events[event](*args)
            except Exception:
                await b.bot.events["on_error"](event, *args)

    def dispatch(self, event, *args, **kwargs):
        super().dispatch(event, *args, **kwargs)
        if event=="interaction" and args and (args[0].data or {}).get("custom_id","").startswith("bdev:"):
            return
        if args and event in EVENTS:
            self._schedule_event(self.forward, "on_" + event, "on_" + event, *args)


EVENTS = set(
    "interaction member_join raw_member_remove audit_log_entry_create member_update raw_message_edit raw_bulk_message_delete message guild_role_update guild_role_delete guild_channel_create guild_channel_update guild_channel_delete raw_message_delete voice_state_update".split()
)


def run():
    from core.process_lock import exclusive

    os.chdir(ROOT)
    Path("data").mkdir(exist_ok=True)
    with exclusive("data/process.lock"):
        return _run_locked()


def _run_locked():
    import getpass
    from logging.handlers import TimedRotatingFileHandler

    logging.basicConfig(
        level=logging.WARNING,
        handlers=[
            TimedRotatingFileHandler(
                "data/errors.log", when="midnight", backupCount=14, encoding="utf8"
            )
        ],
    )
    p = Path("data/token.txt")
    token = os.getenv("DISCORD_TOKEN") or (
        p.read_text(encoding="utf-8-sig").strip() if p.exists() else ""
    )
    if not token:
        if not sys.stdin or not sys.stdin.isatty():
            sys.exit("Задайте DISCORD_TOKEN перед запуском без терминала.")
        token = getpass.getpass("Токен нового приложения Discord: ").strip()
        if not token:
            sys.exit(2)
        p.write_text(token)
    try:
        Gateway().run(token, log_handler=None)
    except (d.LoginFailure, d.PrivilegedIntentsRequired):
        print("Проверьте токен, Server Members и Message Content Intent.")
        sys.exit(2)
