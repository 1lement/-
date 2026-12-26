"""Local Windows entry point. Production entry points never import this module."""
import asyncio
import contextlib
from datetime import datetime
import importlib
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import sys
import time
import webbrowser

ROOT = Path(__file__).resolve().parent
HOME = ROOT / ".pc"
CONFIG = ROOT / ".env.pc"
PRODUCTION = "1583829982092726294"
HOST = "127.0.0.1"


class Problem(Exception):
    pass


def report(message):
    print(message, flush=True)
    with (HOME / "diagnostics.log").open("a", encoding="utf-8") as out:
        print(datetime.now().isoformat(timespec="seconds"), message, file=out)


def configure(mode):
    from dotenv import dotenv_values
    from cryptography.fernet import Fernet
    if not CONFIG.exists():
        shutil.copyfile(ROOT / ".env.pc.example", CONFIG)
    cfg = dotenv_values(CONFIG, encoding="utf-8-sig", interpolate=False)
    # Never pick up the hosting token, socket, domain or developer account.
    for key in list(os.environ):
        if key.startswith(("DISCORD_", "BUNKER_")) or key in {
            "BOT_TOKEN", "PUBLIC_DOMAIN", "SUPERADMIN_IDS", "SHOW_STAFF_ONLINE", "OWNER_ID"
        }:
            os.environ.pop(key)
    port = cfg.get("PORT") or "8765"
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1024 <= int(port) <= 65535:
        raise Problem("PORT в .env.pc должен быть числом от 1024 до 65535.")
    os.environ.update(PORT=str(int(port)), BUNKER_PC_ISOLATED="1", PUBLIC_DOMAIN=f"{HOST}:{int(port)}")
    if mode != "web":
        for key in ("DISCORD_CLIENT_ID", "DISCORD_TOKEN", "DISCORD_CLIENT_SECRET",
                    "BUNKER_DEVELOPER_ID", "SHOW_STAFF_ONLINE"):
            os.environ[key] = (cfg.get(key) or "").strip()
        client = os.environ["DISCORD_CLIENT_ID"]
        if not re.fullmatch("[0-9]{15,20}", client) or client == PRODUCTION:
            raise Problem("Укажите ID отдельного тестового приложения в DISCORD_CLIENT_ID.")
        if not os.environ["DISCORD_TOKEN"]:
            raise Problem("В .env.pc отсутствует тестовый DISCORD_TOKEN.")
        if mode == "all" and not os.environ["DISCORD_CLIENT_SECRET"]:
            raise Problem("Для входа на сайт задайте DISCORD_CLIENT_SECRET в .env.pc.")
        dev = os.environ["BUNKER_DEVELOPER_ID"]
        if dev and not re.fullmatch("[0-9]{15,20}", dev):
            raise Problem("Проверьте BUNKER_DEVELOPER_ID в .env.pc.")
    if mode in ("all", "bot"):
        keyfile = HOME / "local.key"
        if not keyfile.exists():
            if (HOME / "data/vault").exists():
                raise Problem("Восстановите .pc/local.key из резервной копии.")
            with keyfile.open("xb") as out:
                out.write(Fernet.generate_key())
        key = keyfile.read_bytes().strip()
        try:
            Fernet(key)
        except ValueError:
            raise Problem("Повреждён .pc/local.key. Восстановите ключ.")
        os.environ["BUNKER_KEY"] = key.decode("ascii")
    return int(port)


def check_port(port):
    try:
        with socket.socket() as sock:
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((HOST, port))
    except OSError:
        raise Problem(f"Порт {port} занят или недоступен. Проверьте PORT и Redirect URI.")


@contextlib.contextmanager
def single_run():
    with (HOME / "run.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Problem("Локальная копия уже запущена. Используйте STOP-PC.bat.")
        marker = HOME / "running"
        nonce = secrets.token_hex(16)
        request = HOME / ("stop-" + nonce)
        marker.write_text(nonce, encoding="ascii")
        try:
            yield request
        finally:
            marker.unlink(missing_ok=True)
            request.unlink(missing_ok=True)


def stop():
    marker = HOME / "running"
    if not marker.exists():
        return report("Локальная копия не запущена.")
    nonce = marker.read_text(encoding="ascii")
    if not re.fullmatch("[a-f0-9]{32}", nonce):
        raise Problem("Не удалось определить локальный сеанс.")
    (HOME / ("stop-" + nonce)).touch()
    for _ in range(100):
        if not marker.exists() or marker.read_text(encoding="ascii") != nonce:
            return report("Локальный сеанс завершён.")
        time.sleep(0.1)
    raise Problem("Нет ответа на запрос остановки. Проверьте окно запуска и нажмите Ctrl+C.")


async def demo(port):
    from aiohttp import web
    import portal
    import bunker_web
    from main import Offline

    @web.middleware
    async def readonly(request, handler):
        if request.method not in ("GET", "HEAD"):
            raise web.HTTPForbidden()
        if request.path == "/":
            raise web.HTTPFound("/demo")
        if request.path not in {"/demo", "/api/status", "/api/me", "/sw.js", "/build-info"} and not request.path.startswith("/ui/"):
            raise web.HTTPNotFound()
        return await handler(request)

    app = web.Application(middlewares=[portal.loopback_only, readonly])
    bunker_web.mount(app, Offline(), portal.domain_name())
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, HOST, port).start()
    except BaseException:
        await runner.cleanup()
        raise
    return runner


async def connect(client):
    try:
        await asyncio.wait_for(client.login(os.environ["DISCORD_TOKEN"]), 45)
    except asyncio.TimeoutError:
        raise Problem("Истекло время входа в Discord. Проверьте подключение.")
    if str(client.user.id) != os.environ["DISCORD_CLIENT_ID"]:
        raise Problem("Токен и ID приложения не совпадают. Подключение Gateway отменено.")
    await client.connect(reconnect=True)


async def run(mode, port, request):
    import portal
    from core.host import Gateway
    portal.pc_mode = mode
    client = None if mode == "web" else Gateway()
    runner = task = None
    try:
        if mode == "web":
            runner = await demo(port)
        elif mode == "all":
            await portal.start(client)
            runner = portal.runner
            if runner is None:
                raise Problem("Не удалось открыть локальную панель. Проверьте настройки порта.")
        if client:
            report("Discord • подключение тестового бота…")
            task = asyncio.create_task(connect(client))
        if runner:
            url = f"http://{HOST}:{port}" + ("/demo" if mode == "web" else "/panel")
            report(("Демо без Discord • " if not client else "Веб-панель • ") + url)
            if os.name == "nt":
                with contextlib.suppress(webbrowser.Error, OSError):
                    webbrowser.open(url)
        previous = False
        while not request.exists():
            if task and task.done():
                await task
                break
            if client and client.is_ready() != previous:
                previous = client.is_ready()
                report("Discord • подключён" if previous else "Discord • связь прервана")
            await asyncio.sleep(0.3)
    finally:
        if runner:
            await runner.cleanup()
            portal.runner = None
        if client:
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            await client.close()
            for gid in list(client.apps):
                await client.detach(gid)
        portal.pc_mode = None


def main(mode):
    HOME.mkdir(exist_ok=True)
    if mode == "stop":
        return stop()
    if mode not in ("bot", "web", "all", "check"):
        raise Problem("Выберите режим через START-PC.bat.")
    if sys.version_info[:2] != (3, 12):
        raise Problem("Эта сборка для ПК рассчитана на Python 3.12.")
    logging.disable(logging.CRITICAL)
    work = HOME / ("preview" if mode == "web" else ".")
    work.mkdir(exist_ok=True)
    os.chdir(work)
    if mode == "check":
        report("Python 3.12 • проверка компонентов")
        for module in ("discord", "discord.ext.voice_recv", "aiohttp", "PIL", "cryptography",
                       "dotenv", "nacl", "yt_dlp", "imageio_ffmpeg", "miniaudio", "davey",
                       "speech_recognition", "edge_tts"):
            importlib.import_module(module)
        report("Зависимости • OK")
        port = configure("web")
        from core.preflight import validate
        validate(ROOT, require_owner=False)
        import bunker_web
        if not bunker_web.build_info()["complete"]:
            raise Problem("Неполная сборка интерфейса. Распакуйте весь архив.")
        report(f"OAuth2 Redirect URI • http://{HOST}:{port}/oauth/callback")
        check_port(port)
        report("Демо • готово. Подключение Discord не выполнялось.")
        try:
            configure("check")
        except Problem:
            if not any(os.environ.get(k) for k in ("DISCORD_CLIENT_ID", "DISCORD_TOKEN", "DISCORD_CLIENT_SECRET")):
                report("Discord • не настроен. Для демо это допустимо.")
                return
            raise
        if not os.environ["DISCORD_CLIENT_SECRET"]:
            raise Problem("Для режима «Бот и сайт» нужен DISCORD_CLIENT_SECRET.")
        report("Поля Discord заполнены. Токен не проверялся в сети.")
        return
    with single_run() as request:
        port = configure(mode)
        if mode != "bot":
            check_port(port)
        Path("data").mkdir(exist_ok=True)
        asyncio.run(run(mode, port, request))
        report("Остановка завершена.")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) == 2 else "")
    except KeyboardInterrupt:
        print("Остановлено с клавиатуры.")
    except Exception as exc:
        hints = {"LoginFailure": "Проверьте тестовый токен.",
                 "PrivilegedIntentsRequired": "Включите необходимые Gateway Intents.",
                 "ModuleNotFoundError": "Запустите INSTALL-PC.bat повторно.",
                 "ClientConnectorError": "Проверьте соединение с Discord."}
        name = type(exc).__name__
        message = str(exc) if isinstance(exc, Problem) else name + " • " + hints.get(name, "Проверьте доступ к файлам и запустите DIAGNOSTICS.bat.")
        print(message, flush=True)
        with contextlib.suppress(OSError):
            with (HOME / "diagnostics.log").open("a", encoding="utf-8") as log:
                print(datetime.now().isoformat(timespec="seconds"), message, file=log)
        sys.exit(1)
