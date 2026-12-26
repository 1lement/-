"""Optional Steam OpenID 2 callback behind an operator-owned HTTPS reverse proxy."""

import asyncio, re, os, secrets, time, logging
from urllib.parse import urlencode
import discord as d
import aiohttp
from aiohttp import web
import portal

endpoint = "https://steamcommunity.com/openid/login"
ns = "http://specs.openid.net/auth/2.0"
identity = ns + "/identifier_select"
tickets = {}
runner = None


def base():
    if portal.pc_mode:
        return ""
    if portal.runner and os.getenv("PUBLIC_DOMAIN"):
        return "https://" + os.environ["PUBLIC_DOMAIN"]
    url = os.getenv(
        "STEAM_ORIGIN_" + __package__.split(".")[0].split("_")[-1], ""
    ).rstrip("/")
    return url if re.fullmatch(r"https://[A-Za-z0-9.-]+", url) else ""


def callback_url(token):
    gid = __package__.split(".")[0].split("_")[-1]
    return base() + "/steam/" + (gid + "/" if portal.runner else "") + token


def register(b):
    @b.tree.command(
        name="steam", description="Подтвердить владение профилем через Steam"
    )
    async def login(i: d.Interaction):
        if portal.pc_mode or not i.guild or i.guild.id != b.s["guild"] or not (runner or portal.runner):
            return await i.response.send_message(
                "Для авторизации оператору нужно подключить домен HTTPS. Проверка открытых часов работает отдельно.",
                ephemeral=True,
            )
        now = time.monotonic()
        for k, (uid, expiry) in list(tickets.items()):
            if expiry < now or uid == str(i.user.id):
                tickets.pop(k)
        if len(tickets) > 500:
            return await i.response.send_message(
                "Сервис занят. Повторите через пять минут.", ephemeral=True
            )
        token = secrets.token_urlsafe(32)
        tickets[token] = (str(i.user.id), now + 300)
        params = {
            "openid.ns": ns,
            "openid.mode": "checkid_setup",
            "openid.identity": identity,
            "openid.claimed_id": identity,
            "openid.realm": base() + "/",
            "openid.return_to": callback_url(token),
        }
        view = d.ui.View(timeout=300)
        view.add_item(
            d.ui.Button(
                label="Войти через Steam", url=endpoint + "?" + urlencode(params)
            )
        )
        await i.response.send_message(
            "Ссылка действует 5 минут и привяжет Steam к вашему Discord. Не пересылайте её. Пароль вводите только на steamcommunity.com.",
            ephemeral=True,
            view=view,
        )


async def verify(b, request):
    token = request.match_info["token"]
    uid, expiry = tickets.pop(token, (None, 0))
    if not uid or time.monotonic() > expiry:
        raise web.HTTPBadRequest(text="Откройте /steam заново.")
    q = dict(request.query)
    claimed = q.get("openid.claimed_id", "")
    match = re.fullmatch(
        r"https://steamcommunity.com/openid/id/(7656[0-9]{13})", claimed
    )
    signed = set(q.get("openid.signed", "").split(","))
    if not (
        match
        and q.get("openid.identity") == claimed
        and q.get("openid.mode") == "id_res"
        and q.get("openid.op_endpoint") == endpoint
        and q.get("openid.ns") == ns
        and q.get("openid.return_to") == callback_url(token)
        and {"claimed_id", "identity", "op_endpoint", "return_to", "response_nonce"}
        <= signed
    ):
        raise web.HTTPBadRequest(text="Подтверждение отменено. Повторите /steam.")
    q["openid.mode"] = "check_authentication"
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=10)
        ) as client:
            async with client.post(endpoint, data=q, allow_redirects=False) as response:
                if (
                    response.status != 200
                    or "is_valid:true" not in (await response.text()).splitlines()
                ):
                    raise web.HTTPForbidden()
    except (aiohttp.ClientError, TimeoutError):
        raise web.HTTPServiceUnavailable(
            text="Steam недоступен. Повторите /steam."
        ) from None
    g = b.bot.get_guild(b.s["guild"])
    sid = match[1]
    if b.busy or not g or not g.get_member(int(uid)) or b.bunker.maintenance(b.s):
        raise web.HTTPConflict(text="Сервер недоступен. Повторите позже.")
    ids = b.s.setdefault("verified9", {})
    if (
        ids.get(uid, sid) != sid
        or sid in b.s.get("black", {})
        or uid in b.s.get("black", {})
        or any(other != uid and v == sid for other, v in ids.items())
    ):
        raise web.HTTPConflict(text="Обратитесь в поддержку клана.")
    ids[uid] = sid
    b.db.save()
    return web.Response(
        text="Steam подтверждён. Вернитесь в Discord.",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


async def start(b):
    if not b.community.enabled(b, "steam"):
        return
    global runner
    if portal.runner or not base() or runner:
        return
    app = web.Application()

    async def callback(request):
        return await verify(b, request)

    app.router.add_get("/steam/{token}", callback, allow_head=False)
    local = web.AppRunner(app, access_log=None)
    try:
        await local.setup()
        await web.TCPSite(
            local,
            "127.0.0.1",
            int(os.getenv("STEAM_PORT_" + str(b.bot.guilds[0].id), "8796")),
        ).start()
        runner = local
    except OSError:
        await local.cleanup()
        logging.exception("Steam OpenID • порт 8796")
