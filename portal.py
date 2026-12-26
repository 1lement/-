"""One HTTPS front end for the gateway. No API keys in guild stores or URLs."""

import asyncio, os, re, secrets, time, html
from pathlib import Path
import aiohttp
from aiohttp import web
from cryptography.fernet import Fernet, InvalidToken

tickets = {}
root = Path("data/vault")
runner = None
# Only pc.py sets this in-process. HTTP headers and .env cannot enable it.
pc_mode = None


def origin(domain):
    if pc_mode and domain == domain_name():
        return "http://" + domain
    return "https://" + domain


@web.middleware
async def loopback_only(request, handler):
    if request.host != domain_name() or request.remote != "127.0.0.1":
        raise web.HTTPForbidden()
    if request.headers.get("Origin", origin(domain_name())) != origin(domain_name()):
        raise web.HTTPForbidden()
    return await handler(request)


def path(gid):
    return root / (str(int(gid)) + ".bin")


def cipher():
    return Fernet(os.environ["BUNKER_KEY"].encode())


def read(gid):
    p = path(gid)
    if not p.exists():
        return None
    try:
        prefix, key = cipher().decrypt(p.read_bytes()).decode().split(":", 1)
        if prefix == str(gid):
            return key
    except (InvalidToken, ValueError, KeyError):
        return None
    return None


def save(gid, key):
    root.mkdir(mode=0o700, exist_ok=True)
    file = path(gid)
    tmp = file.with_suffix(".tmp")
    tmp.write_bytes(cipher().encrypt(f"{gid}:{key}".encode()))
    tmp.chmod(0o600)
    tmp.replace(file)


def revoke(gid):
    for k, item in list(tickets.items()):
        if item[1].id == gid or item[0] <= time.monotonic():
            tickets.pop(k, None)


failure = "Форма ещё не запущена. Повторите через минуту и проверьте логи работы BotHost."


def domain_name():
    if pc_mode:
        return "127.0.0.1:" + str(int(os.environ["PORT"]))
    raw = os.getenv("PUBLIC_DOMAIN", "").strip().lower()
    if not raw:
        raise ValueError("Нет PUBLIC_DOMAIN в окружении бота. В BotHost добавьте PUBLIC_DOMAIN со значением вашего домена и перезапустите бота.")
    name = raw.removeprefix("https://").rstrip("/")
    if len(name)>253 or "." not in name or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in name.split(".")):
        raise ValueError("Неверный PUBLIC_DOMAIN. Укажите только имя домена без порта, пути и кавычек, затем перезапустите бота.")
    return name


def issue(g, user, delegated=None):
    domain = domain_name()
    if not runner:
        raise ValueError(failure)
    revoke(g.id)
    token = secrets.token_urlsafe(32)
    tickets[token] = (time.monotonic() + 300, g, user.id, g.owner_id, delegated)
    return f"{origin(domain)}/connect/{token}"


async def valid(key):
    if not re.fullmatch("[a-fA-F0-9]{32}", key):
        return False
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=8)
        ) as client:
            async with client.get(
                "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/",
                params={"key": key, "steamids": "76561197960265729"},
                allow_redirects=False,
            ) as resp:
                return resp.status == 200 and isinstance(
                    (await resp.json())["response"]["players"], list
                )
    except (aiohttp.ClientError, TimeoutError, KeyError, TypeError, ValueError):
        return False


def page(body, status=200):
    return web.Response(
        text="""<!doctype html><html lang="ru"><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>БУНКЕР • Steam</title>
<style>body{background:#09141b;color:#eff8ff;font:18px/1.6 system-ui;max-width:510px;margin:12vh auto;padding:24px}
main{background:#13232e;border-top:4px solid #ff8645;padding:28px;border-radius:12px}
input,button{box-sizing:border-box;width:100%;padding:15px;margin-top:12px;border:0;border-radius:8px;font-size:17px}
button{color:#08151e;background:#69f5cb;font-weight:700}b{color:#ff8645;letter-spacing:4px}</style>
<main><b>БУНКЕР / STEAM</b>"""
        + body
        + "</main></html>",
        status=status, content_type="text/html",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
        },
    )


def permitted(item):
    _, g, uid, initial, valid_role = item
    return g.owner_id == initial and (
        uid == g.owner_id or bool(valid_role and valid_role())
    )


async def connect(request):
    token = request.match_info["token"]
    item = tickets.get(token)
    if not item or item[0] <= time.monotonic() or not permitted(item):
        return page(
            "<p>Ссылка недействительна. Откройте /settings → Steam в Discord.</p>"
        )
    until, g, uid, _, _ = item
    if request.method == "GET":
        return page(
            f"<h2>{html.escape(g.name)}</h2>Сервер {g.id}. Введите только Steam Web API Key. Пароль Steam здесь не нужен."
            '<form method=post><input required name=key type=password autocomplete=off pattern="[a-fA-F0-9]{32}" placeholder="Steam Web API Key"><button>Проверить и подключить</button></form>'
        )
    if request.headers.get("Origin") != origin(domain_name()):
        print("Steam Web • Origin отсутствует, скрыт или не совпадает с PUBLIC_DOMAIN")
        return page("<h2>Проверка адреса не пройдена</h2>Браузер скрыл адрес формы или он отличается от домена бота. Ключ не сохранён. Откройте новую ссылку из Discord в обычном браузере. Если ошибка повторится, сверьте PUBLIC_DOMAIN с доменом BotHost.", status=403)
    data = await request.post()
    key = data.get("key", "")
    if not isinstance(key, str) or not await valid(key.strip()):
        return page(
            "<p>Steam не подтвердил ключ. Проверьте его и повторите попытку. Старый ключ сохранён.</p>"
        )
    if tickets.get(token) != item or time.monotonic() >= until or not permitted(item):
        return page("<p>Ссылка устарела. Запросите новую.</p>")
    revoke(g.id)
    save(g.id, key.strip())
    return page(
        "<h2>Steam подключён</h2>Проверьте /diag в Discord. Можно закрыть страницу."
    )


async def start(host):
    global runner, failure
    if runner or pc_mode == "bot":
        return
    try:
        domain_name()
        if not os.getenv("BUNKER_KEY", "").strip():
            raise ValueError("Не задан BUNKER_KEY. Добавьте ключ шифрования в окружение BotHost и перезапустите бота.")
        try:
            cipher()
        except (ValueError, TypeError):
            raise ValueError("Неверный формат BUNKER_KEY. Восстановите исходный ключ целиком, включая знак = в конце, без пробелов и кавычек.")
        raw = os.getenv("PORT","8080").strip()
        if not re.fullmatch("[0-9]{1,5}", raw) or not 1 <= int(raw) <= 65535:
            raise ValueError("Неверный PORT. Укажите 8080 в окружении и в настройках домена BotHost.")
        port = int(raw)
    except ValueError as exc:
        failure = str(exc)
        print("Steam Web •", failure, flush=True)
        return
    import bunker_releases, logging
    try:
        bunker_releases.history()
    except Exception:
        logging.exception("История обновлений временно недоступна")
    app = web.Application(client_max_size=131072)
    if pc_mode:
        app.middlewares.append(loopback_only)

    async def openid(request):
        app = host.apps.get(int(request.match_info["gid"]))
        if not app or not app.community.enabled(app, "steam"):
            raise web.HTTPNotFound()
        return await app.steam_login.verify(app, request)

    app.router.add_get(r"/steam/{gid:[0-9]+}/{token}", openid, allow_head=False)
    app.router.add_get("/connect/{token}", connect, allow_head=False)
    app.router.add_post("/connect/{token}", connect)
    r = web.AppRunner(app, access_log=None)
    import bunker_web
    bunker_web.mount(app, host, domain_name())

    async def health(request):
        return web.Response(text="BUNKER Steam Web OK")
    app.router.add_get("/healthz", health)
    try:
        await r.setup()
        socket = os.getenv("BUNKER_SOCKET")
        site = web.TCPSite(r, "127.0.0.1", port) if pc_mode else (
            web.UnixSite(r, socket) if socket else web.TCPSite(r, "0.0.0.0", port))
        await site.start()
    except OSError as exc:
        await r.cleanup()
        failure = f"Не удалось открыть порт {port} (код {exc.errno}). Проверьте занятость порта и задайте одинаковый свободный порт в PORT и настройках домена."
        print("Steam Web •", failure, flush=True)
        return
    runner = r
    print(f"Steam Web • запущен на порту {port}", flush=True)

