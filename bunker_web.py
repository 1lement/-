import bunker_setup
import bunker_studio as studio
from bunker_roles import manages
import bunker_config as config_api
import bunker_releases, bunker_guard
import bunker_access as access
import portal, bunker_accounts as accounts
import bunker_player
"""Owner sessions are scoped to one Discord guild and this bot process."""
import secrets
import time
import re
import hashlib
import logging
from functools import lru_cache
import bunker_media as media
from pathlib import Path
from aiohttp import web

assets = Path(__file__).with_name("bunker_ui")
links, sessions = {}, {}
cookie = "__Host-bunker"
headers = {"Cache-Control":"no-store", "Referrer-Policy":"no-referrer",
           "Content-Security-Policy":"default-src 'self'; img-src 'self' https://cdn.discordapp.com https://ru-wiki.rustclash.com/img/items40/ https://ru-wiki.rustclash.com/img/bb/; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"}

API_ERROR_CODES = {
    400: "invalid_request", 401: "auth_required", 403: "forbidden",
    404: "not_found", 409: "conflict", 429: "rate_limited",
    500: "internal_error", 503: "unavailable",
}

BUILD_ID = "hud12-12"
# The checked hashes identify the UI files in the release independently of caches.
UI_SHA256 = {
    "progress.js": "d49416f7d36dba827c1aa0ddcfdcb645eac7f4766f39f24fb3b93b8191290adc",
    "progress.css": "da8e010ecb3e5d5b4ef4db161b2945343e80ec43f21e98ee49ee4b2236418f05",
    "arena.css": "fb505ba771780b8a79b333fde6e72f3aa7d8f435b7b59e809a0a7fe696957494",
    "arena.js": "0a12f2841f34a588f5081c9fb7b924a0774e70b32420f8e18c24b2c738ccc91a",
    "terrain.svg": "25cf785f5e0e99d669a4d030461081578fc8aad490dc5c94d0635f206a3be7bd",
    "drift.svg": "0dd36499b91f86bbde1a18215679e2bd32cd01df9072f000beaa8781b6da049c",
    "tactical.css": "da26b6f7b32e5a7e17552af049aac3d3f148cb9385d9d0bca33f02a90874db29",
    "desk.css": "21f2be986ad6eb85601ceaddaf5f1f5c0644c9f058d5801b82ea30e25b43f940",
    "winter.js": "d053993fa8ed83b512bb15d58660d65e23371b9cceb53b4e36f1e1a3b4ac1392",
    "desk.js": "e5f58d9a315c286c89a0436eed095c6b52f4e4beba8caf92d044f35019f9da64",
    "field.css": "e4e78e56c80665ac38f6394022dce47668f52538412faf3c33220a33da5158fe",
    "outpost.webp": "ecb4803c9df0006e036a6ee1727fb0b41feb1e69397bbe81d2d653ff09226526",
    "index.html": "f2b3300db0f80a20803f7c7f472f1077b54b2adc6dcdaf0a1642c2acc2d8a217",
    "style.css": "0323d3ece74947cd94326713e0b7b9b219f63aa56f7d82f2dd7c0ba9b961bb70",
    "deck.css": "f999a599d381fcad8bc29adaa1a839e3ae84f9fee6e12aa9ca98da2bdd879fbb",
    "studio.css": "00609d56517d26d541d6537ea466bb2167ec081a31d93ec681f4ecde0fd48241",
    "app.js": "afcd6ec21b1e611c4aad7824fed1aa77e98358e4bb1dce4821514091a2180864",
    "account.js": "89b20e7ddf70defd712e75872a31cae65cc788c7ad2d4c7fcd80229af1d89507",
    "member.js": "a296c81e15147ed5a8365a6dbdc1b058067df1c22b5a157a9fc1bed8ffdfc675",
    "hub.js": "1e4130d237bd5869cae6bb4908c4028460301fb04471cbcc4bd1af4c54de55ea",
    "dashboard.js": "1613198bf811df6de97ff4cca423483425a21506ed131417e4b301e4fbc54959",
    "manual.js": "2d087708c722266eb9a85bcbc1b7cdb220302fd73f94eb63d61dbbc3e51986fb",
    "command.js": "1cd557ccd9ca88087909aa3dd9fb7eb32a70f5343d0e54c96fa15b726dedb9b4",
    "studio.js": "08d6d8a31614ea471a686e2ea00f1879cb745fc59a5e9373f65bbbb9a9a8eebb",
    "bunker.webmanifest": "b0b092f4e3460ed819fcd2d4f9221c03fa0a3870ed1595853f186bde41a1ac38",
    "field-hero.png": "74874a6cc50be2afdf3cf94ada884579cdbb7548b0802626d1c25333b3786793",
    "field-hero.webp": "866a18d4449520cd77d06f56f63c41b6ebb37c76668e1890a532bfa1f24a7a92",
    "base.webp": "22c0bf07f474a3391aed3a70df1510e5f88998540c41f2754fa7785f44be4d18",
    "brand.svg": "f62e82406379e0cf8fd6c0f3af41ac0f94e88177a785b697530454e506d28467",
    "dusk.jpg": "3e15571883f12bbba885a0b725bb4e0c0a330315c6c951bbfffa038b3ee2db40",
    "cyrillic.woff2": "62cc01daef72c3ea76a258445368d2f4ab8d05a91f91c53fd12f7c42e3325942",
    "latin.woff2": "f052ee44c3728dfd23aba8a4567150bc314d23903026fbb6ad089422c2df56af",
    "font.ttf": "bc0abcc660bd8b7ad3000ecb2898a27c58a29a50f7ec81652fa12e75148d09df",
    "flow.css": "1c968a9b4bb0d6ea2e53869c58b2bd411212e12b707b89b53162aea0a36a10b2",
    "settings.js": "1c50cde3845c1d07a2a4ac3ba09e01bb086faee5c5e788fe92cbdc6eb9080541",
    "discord-controls.js": "9de9873e163c04cce6253fe22b58de1173403bbaca7438f19c07347f7ea3fe40",
    "motion.js": "339fa411a5d86859220cc4348980c5f2b4f8af3fde99ac7aa30aeb77a5d99b80",
    "demo-flow.js": "08c18e2ea1e3f80f2ae57db03823e86acc907932df510b5015300c748aad017b",
    "recruit-open.gif": "878f478342e60f465a3ed69c60cd256bc3b8dd5ca4ebb91d900e2d70a2f24473",
    "recruit-closed.gif": "dbfc8648db9c9618c77129535d1481964248ea5635faf80d1b9df33a3024ad6f",
    "immersive.css": "9562143f17fe239f5b3e40f7b78a00deb074890aa50b615e2135b64f35911714",
    "immersive.js": "98ba4f7934f1a6c09ceb21ac7947bbe29b24575e97b48fb6f0ff680a421102f0",
    "sw.js": "aa5f2dab78a12d043e9d432190f8127bf7f800828a0ea36c82d2c9d3995cf471",
    "raid.js": "247ce9e73fe7f103a56233bc37aaafdaa363be6dde430c132543da966b7f772d",
    "network.js": "ab194281ed36a7f78fd310582a38dfbb27a08be1d20101f8f493b78774115b69",
    "brand-banner.webp": "cd916de236711e2e64f871296c77ac040b462ca78067cf94419ffeb7cd06132e",
    "brand-avatar.webp": "9d43cc869a9ac7126ee5a6941bc1c0735c4b8d1385c4db4276694a3300474430",
    "app192.png": "5afc06de63dce6a964aac2ffa5b5582a1fe93e086e200459c736276b98e1abfc",
    "app512.png": "bec4d4f72ea6b235ff97bc33df09163980f5ca0fb0006acf5a797c7b3cfac583",
    "bnkr_airdrop.png": "eea90571048802fabb40160cf0662441ade67945ecdf9d8b1b49e5544960e1ea",
    "bnkr_alarm.png": "de3f19746fc0f224a352195b130914940dc38405b01edd39aae5f80308199412",
    "bnkr_application.png": "bf605a31d2424445f9af60e91e943f5b32c221a1d46079f2f845dfdcfe1e3bb1",
    "bnkr_approved.png": "19b3d03a8c4a97bff16bb78e51b555e48aff3e3eb286eecff4985bed495d1ce7",
    "bnkr_audit.png": "8b3f9023461fcf8645d9cef74517b53d3ff32793749a228dd916ff43b84f2bcd",
    "bnkr_ban.png": "d8edc81462360a1801ca0392cfab3c8f0b5a9f8e6e1d0047f53a108390363cfc",
    "bnkr_build.png": "e80ab6cf98094c587cb38c6fb9b55046dcbc59ae5191eb879caf259ce91484ba",
    "bnkr_bunker.png": "1848f655ce11ff87cf407691ebc5dd1ea01a76ccf0314f7a9e16e2484d2a49d6",
    "bnkr_clan.png": "701ca36786348b4dbdab5e98d581fc9a96965a80d38b407b78c7823dec93c68c",
    "bnkr_contract.png": "1fa043729ddcf74e1846f540c468f297cf488ede98c8e9f863a8dc9bb4b35cd0",
    "bnkr_farm.png": "6493ab01e1cc9321f0d10b12d991d53173bda8afbaa6744b31a46c7710d23d29",
    "bnkr_key.png": "92e00db88d0a86a7d8c503aa22f3ebf700d2fc167397dbe3bf8adb49be36bbd3",
    "bnkr_leader.png": "fc9622c201d475136081773ed8823ae9f5a98374c7e45efd11abe9e8454a1ff4",
    "bnkr_loading.png": "83d2bf8129a11e7acaa6448babafe07b19a8e4b8c9c9ac06d5cef1f822e255f2",
    "bnkr_lock.png": "40063d7c281b438bb96122125dbb46367550c2243a655e4d49ae0676c42d8b63",
    "bnkr_loot.png": "6b5a0bf618f27495d8ecc625a21ae2e04b55895d70dbf6a51672def2d024c801",
    "bnkr_map.png": "d8cc2dad7fbb727f39e8f37bba61ff334a736b27b5aa8b6a9465cd701189f06e",
    "bnkr_mic.png": "581516e58a3bf5a147933147831fe8d7accb809558e6ea6092d933e99b1eaef8",
    "bnkr_music.png": "582efa6fdd76dd06a0cdd634a11db046b2bce78d44a0b3166b99fa417521430e",
    "bnkr_officer.png": "fb8a85419818f8ac8d768e0c99fd184016bb60206922e7d7cd9910580c464365",
    "bnkr_offline.png": "289102d4093db880807e7a381e18d731d9643836ce8396ac59a15b3f7e986e05",
    "bnkr_online.png": "80a35c9cbf319be6e29a9b6fb6b86193a1802bf4bd01cd9d5de7b8da82168cb7",
    "bnkr_pro.png": "0ab12e5c968c426e72e588c7084ce2ed14e81acbea7a383f357bd58cc80c26dc",
    "bnkr_profile.png": "08003ec02e07d833acd49fdead2c7987e19871bd25c91dc2f1b8855195ef76d5",
    "bnkr_raid.png": "1cf9c582eba2f21310d3fbd0b654ebfcdf04d1306de346a8008e399690ca3428",
    "bnkr_rally.png": "525f8aa516238c4a06d768ed9c3af803dd527a4c419bdd4bbd142cc2d77267d1",
    "bnkr_rank.png": "4016925e80f194166fb41eec71a3b599dd590f77e41ced602f9dec64493aa8f5",
    "bnkr_recruit_closed.png": "2fd435459ea5df0073a525bf9036539f60354ce882d3f37542fb2ee49c33fd0c",
    "bnkr_recruit_open.png": "884d8937d06a3499dd5817d206c4542226b41aa43eb4450904cdb869ada6ed85",
    "bnkr_rejected.png": "d1a0908fd3454dfd97642157be1d54128854a43ebce088258c9147c0c2d2075c",
    "bnkr_scrap.png": "bb50bd736b233b0d34c17f17b232ac55b172567a8d5f394ec2b383ea45f61e2d",
    "bnkr_settings.png": "abbb88d21a645273dfe2fd874df2da9407c55f301f95cf10a62c1feb3b589951",
    "bnkr_shield.png": "70674c03cc2feaa9a054c68d043a6d93cb9c9d76b483ce397bd3cfc1fa622ab9",
    "bnkr_stats.png": "81f062f2911174634d8f308c0c9cfde55e9de7afd6b477dad879105ac7444343",
    "bnkr_support.png": "21c9ce7866544da6d0fe4e53f4bad25388d53c1b36e0918abcd7e9a50405ebf2",
    "bnkr_ticket.png": "9984460db90733895eee8d2c3cf8c1b95d25c02da5e50082eabaee95edb5c912",
    "bnkr_vault.png": "2b088d017b90b80f4621654bbc1ff16f2acf3115158721670734f32de5ad6e36",
    "bnkr_warning.png": "95c1c1bbce783eb6668f72c0236ae0ba5bb72695de0868f94a4f394f3070397a",
    "bnkr_wipe.png": "32d29dbab39d5db8ea63c4fdeb0bc8310377fbcfdf6ac72b1b1c2044a52a785a",
    "bnkr_workbench.png": "745f8dc8727538ee81ec57c75cedfb973887e4ea713d45008d4e3beb492db3b1",
}

@lru_cache(maxsize=256)
def file_hash(path, mtime_ns, size):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_info():
    actual = {}
    for name in UI_SHA256:
        path = assets / name
        try:
            stat = path.stat()
            actual[name] = file_hash(path, stat.st_mtime_ns, stat.st_size)
        except OSError:
            actual[name] = None
    try:
        match = re.search(r'<meta name="bunker-build" content="([^"]+)">', (assets/"index.html").read_text(encoding="utf-8"))
    except OSError:
        match = None
    ui_build = match.group(1) if match else None
    mismatched = [name for name, value in UI_SHA256.items() if actual.get(name) != value]
    return dict(build=BUILD_ID, ui_build=ui_build, complete=ui_build==BUILD_ID and not mismatched and bool(actual),
                mismatched=mismatched, files=actual)


def announcement_fields(fields):
    if not isinstance(fields,list) or len(fields)>6:
        raise web.HTTPBadRequest(text="Допустимо до шести дополнительных полей.")
    for row in fields:
        if (not isinstance(row,dict) or not isinstance(row.get("name"),str)
            or not isinstance(row.get("value"),str) or not 1<=len(row["name"].strip())<=80
            or not 1<=len(row["value"].strip())<=400 or type(row.get("inline")) is not bool):
            raise web.HTTPBadRequest(text="Проверьте название и текст каждого поля.")
    return fields


def prune():
    for store in (links, sessions):
        for key, row in list(store.items()):
            if row[0] <= time.monotonic():
                del store[key]


def issue(g, domain, uid=None):
    prune()
    key = secrets.token_urlsafe(32)
    links[g.id] = (time.monotonic()+300, g, g.owner_id if uid is None else uid, key)
    from portal import origin
    return f"{origin(domain)}/panel#{g.id}.{key}"


def mount(app, host, domain):
    from portal import origin
    expected_origin = origin(domain)
    secure = expected_origin.startswith("https://")
    cookie = "__Host-bunker" if secure else "bunker-pc"

    @web.middleware
    async def api_error_catalog(request, handler):
        try:
            return await handler(request)
        except web.HTTPException as exc:
            if not request.path.startswith("/api/"):
                raise
            request_id = secrets.token_hex(4)
            code = API_ERROR_CODES.get(exc.status, "http_error")
            logging.warning("Panel API %s %s · %s · %s", request.method, request.path, code, request_id)
            response_headers = {
                **headers,
                "X-Bunker-Error-Code": code,
                "X-Bunker-Request-ID": request_id,
                "Cache-Control": "no-store",
            }
            return web.json_response(
                {"error": {"code": code, "message": exc.text or code,
                            "request_id": request_id, "status": exc.status}},
                status=exc.status,
                headers=response_headers,
            )
        except Exception:
            if not request.path.startswith("/api/"):
                raise
            request_id = secrets.token_hex(4)
            logging.exception("Panel API internal error · %s", request_id)
            return web.json_response(
                {"error": {"code": "internal_error",
                            "message": "Внутренняя ошибка панели.",
                            "request_id": request_id, "status": 500}},
                status=500,
                headers={
                    **headers,
                    "X-Bunker-Error-Code": "internal_error",
                    "X-Bunker-Request-ID": request_id,
                    "Cache-Control": "no-store",
                },
            )

    app.middlewares.append(api_error_catalog)
    accounts.mount(app,domain,sessions,cookie,headers)
    async def build(request):
        return web.json_response(build_info(), headers=headers)
    app.router.add_get("/build-info", build)
    async def status(request):
        client = next((x for x in (host,getattr(host,"client",None),getattr(host,"bot",None))
                       if callable(getattr(x,"is_ready",None)) and hasattr(x,"guilds")),None)
        if client is None:
            client = next((app.bot for app in host.apps.values() if hasattr(getattr(app,"bot",None),"is_ready")),None)
        ready = bool(client and client.is_ready())
        count = sum(access.allowed(g.id) for g in client.guilds) if ready and hasattr(client,"guilds") else None
        return web.json_response(dict(online=ready if client else None,servers=count),headers=headers)

    async def updates(request):
        return web.json_response(bunker_releases.history(),headers=headers)

    async def homepage(request):
        return web.json_response(access.home_content(),headers=headers)

    async def service_worker(request):
        return web.FileResponse(assets/'sw.js',headers={**headers,'Service-Worker-Allowed':'/'})

    app.router.add_get('/api/home-content',homepage)
    app.router.add_get('/sw.js',service_worker)

    app.router.add_get("/api/updates",updates)
    app.router.add_get("/api/status",status)
    async def spectator(request):
        import bunker_spectator
        bunker_guard.limit(request,None)
        gid=request.query.get("g","")
        if not re.fullmatch(r"[1-9][0-9]{0,19}",gid):
            raise web.HTTPNotFound()
        b=host.apps.get(int(gid))
        if not b or b.s.get("guild")!=int(gid) or not access.allowed(int(gid)):
            raise web.HTTPNotFound()
        cup=bunker_spectator.find(b.s,request.query.get("cup"),request.query.get("key"))
        if not cup:
            raise web.HTTPNotFound(text="Ссылка на сетку недоступна или отозвана.")
        return web.json_response(bunker_spectator.projection(cup),headers=headers)
    app.router.add_get("/api/spectator",spectator)
    async def ready(request):
        from bunker_diagnostics import readiness
        result=readiness(host,access)
        return web.json_response(result, status=200 if result["ready"] else 503,headers=headers)
    app.router.add_get("/readyz",ready)
    async def identity(request):
        prune()
        sid=request.cookies.get(cookie,"")
        access.restore(sid,sessions,accounts.accounts)
        row=sessions.get(sid)
        account=accounts.accounts.get(sid)
        result=dict(contact=access.dev(),notice=access.pref("notice"),maintenance=bool(access.pref("maintenance")))
        if row:
            _,g,uid=row
            if account:
                result.update(uid=str(uid),name=account["name"],avatar=account.get("avatar"),
                              developer=access.dev()==str(uid),oauth=True)
            elif g and manages(host,g,uid) and access.allowed(g.id):
                result.update(uid=str(uid),name=getattr(getattr(g,"owner",None),"display_name","Владелец"),oauth=False)
        return web.json_response(result,headers=headers)
    async def contact(request):
        if access.dev():
            raise web.HTTPFound("https://discord.com/users/"+access.dev(),headers=headers)
        raise web.HTTPFound("/about#contact",headers=headers)
    app.router.add_get("/api/me",identity)
    app.router.add_get("/contact",contact)
    async def static(request):
        name = request.match_info.get("asset", "index.html")
        if request.path=="/developer":
            sid=request.cookies.get(cookie,"")
            prune()
            access.restore(sid,sessions,accounts.accounts)
            row=sessions.get(sid)
            if not row or sid not in accounts.accounts or not access.dev() or str(row[2])!=access.dev():
                raise web.HTTPForbidden(text="Доступ только для разработчика.",headers=headers)
        if name in media.UI or (name in UI_SHA256 and name != "index.html"):
            return web.FileResponse(assets/name, headers=headers)
        if name == "index.html" and request.path != "/demo-classic":
            if request.method=="GET":
                access.web_metric("views")
            return media.page(assets, headers)
        if request.path == "/demo-classic":
            if request.method=="GET":
                access.web_metric("views")
            policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; sandbox allow-scripts allow-forms allow-modals"
            return web.FileResponse(assets/"demo.html",headers={**headers,"Content-Security-Policy":policy})
        if name not in {"bunker.webmanifest","app192.png","app512.png","studio.js","studio.css","command.js","deck.css","latin.woff2","cyrillic.woff2","dusk.jpg","field-hero.png","index.html","style.css","app.js","hub.js","member.js","account.js","viewer.js","model.glb","brand.svg","manual.js","dashboard.js","base.webp","font.ttf"}:
            raise web.HTTPNotFound()
        return web.FileResponse(assets/name, headers=headers)

    async def api(request):
        data = {}
        prune()
        accounts.cleanup(sessions)
        action = request.match_info["action"]
        sid = request.cookies.get(cookie, "")
        bunker_guard.limit(request,sid if sid in sessions else None)
        if request.method == "POST":
            if request.headers.get("Origin") != expected_origin or request.content_type != "application/json":
                raise web.HTTPForbidden()
            try:
                data = await request.json()
                if not isinstance(data, dict):
                    raise ValueError()
            except ValueError:
                raise web.HTTPBadRequest()
        elif action in ("clan-top","clan-top-active"):
            data=dict(request.query)
            data["recruiting"]=data.get("recruiting","0") in ("1","true")
        elif action != "state":
            raise web.HTTPNotFound()
        access.restore(sid,sessions,accounts.accounts)
        if action == "logout":
            access.forget(sid)
            sessions.pop(sid, None)
            resp = web.json_response({}, headers=headers)
            resp.set_cookie(cookie,"",secure=secure,httponly=True,max_age=0,path="/")
            return resp
        if action == "login":
            gid, _, key = str(data.get("token","")).partition(".")
            row = links.get(int(gid)) if gid.isdecimal() and len(gid)<=20 else None
            if not row or not key.isascii() or not secrets.compare_digest(key,row[3]):
                raise web.HTTPUnauthorized()
            _, g, uid, _ = links.pop(int(gid))
            if not manages(host,g,uid) or not access.allowed(g.id):
                raise web.HTTPForbidden()
            access.forget(sid)
            sessions.pop(sid,None)
            sid = secrets.token_urlsafe(32)
            sessions[sid] = (time.monotonic()+1800,g,uid)
            resp = web.json_response({},headers=headers)
            resp.set_cookie(cookie,sid,secure=secure,httponly=True,samesite="Strict",path="/",max_age=1800)
            return resp
        if action=="clan":
            return web.json_response(studio.public(host,data.get("key")),headers=headers)
        if action in ("clan-top","clan-top-active"):
            limit=data.get("limit",50)
            return web.json_response(access.clan_top_active(host,limit,data.get("search",""),
                data.get("recruiting",False),data.get("sort","voice"),data.get("offset",0),data.get("filters")),headers=headers)
        if action=="players":
            import bunker_network
            return web.json_response(bunker_network.players(data),headers=headers)
        if action=="clan-profile" and data.get("op")=="get":
            gid=data.get("gid")
            if not isinstance(gid,str) or not re.fullmatch(r"[0-9]{15,20}",gid):
                raise web.HTTPBadRequest(text="Неверный ID сервера.")
            profile=access.clan_profile_get(gid)
            row=sessions.get(sid)
            selected=host.get_guild(int(gid))
            owner=bool(row and selected and (row[1] is selected or sid in accounts.accounts)
                       and access.allowed(gid) and manages(host,selected,row[2]))
            developer=bool(row and sid in accounts.accounts and access.dev()==str(row[2]))
            if not profile and owner and access.allowed(gid):
                access.clan_auto_add(host,gid,selected.name)
                profile=access.clan_profile_get(gid)
            # Seed all synchronized fields before issuing the edit revision.
            # Otherwise the first periodic telemetry update invalidates a new draft.
            if profile and owner:
                profile=access.clan_sync_profile(host,gid,sample=False)
            if not profile:
                return web.json_response({},headers=headers)
            if not profile["is_public"] and not owner and not developer:
                raise web.HTTPForbidden()
            profile["available"]=access.clan_available(host,gid)
            if owner or developer:
                profile['edit_revision']=access.clan_revision(profile)
            if profile['is_public']:
                profile['report_revision']=access.clan_revision(profile)
            return web.json_response(profile if owner or developer else access.public_clan(profile),headers=headers)
        if action=="developer" and (sid not in sessions or sid not in accounts.accounts or
                not access.dev() or str(sessions[sid][2])!=access.dev()):
            raise web.HTTPForbidden()
        if action=="ideas" and data.get("op","read")=="read" and sid not in sessions:
            return web.json_response(studio.ideas(None,data,False),headers=headers)
        if sid not in sessions:
            raise web.HTTPUnauthorized()
        expiry, g, uid = sessions[sid]
        account=accounts.accounts.get(sid)
        if not account and g:
            if not manages(host,g,uid) or not access.allowed(g.id):
                sessions.pop(sid,None)
                raise web.HTTPForbidden()
            if data.get("gid") is not None and str(g.id)!=data["gid"]:
                raise web.HTTPConflict()
        if action in ('directory','directory-reports'):
            if not account:raise web.HTTPUnauthorized()
            import bunker_network
            handler=bunker_network.directory if action=='directory' else bunker_network.reports
            return web.json_response(handler(uid,data),headers=headers)
        if action in ('player-ad','wipe-ready','system-health','player-moderate','analytics-export'):
            import bunker_network
            if not account and not (action=='wipe-ready' and g and str(g.id)==data.get('gid') and host.get_guild(g.id) is g):
                raise web.HTTPUnauthorized()
            if action in ('system-health','player-moderate'):
                if access.dev()!=str(uid):raise web.HTTPForbidden()
                result=bunker_network.health(host) if action=='system-health' else bunker_network.moderate(data)
            elif action=='analytics-export':
                gid=access.field(data,'gid',20)
                if not re.fullmatch(r'[0-9]{15,20}',gid):raise web.HTTPBadRequest()
                selected=host.get_guild(int(gid));target=host.apps.get(int(gid))
                if not selected or not target or not manages(host,selected,uid) or not access.allowed(gid) or access.plan(gid)['name']!='Pro':
                    raise web.HTTPForbidden()
                overview=accounts.overview(target,selected)
                result=dict(days=overview['days'])
            elif action=='player-ad':
                result=bunker_network.player(uid,account,data)
            elif data.get('op')=='publish':
                import bunker_wipe_publish
                gid=access.field(data,'gid',20)
                if not re.fullmatch(r'[0-9]{15,20}',gid):raise web.HTTPBadRequest()
                selected=host.get_guild(int(gid));target=host.apps.get(int(gid))
                if not selected or not target or not manages(host,selected,uid):
                    raise web.HTTPForbidden()
                result=await bunker_wipe_publish.publish(target,selected,uid,data)
            else:
                result=bunker_network.readiness(host,uid,data)
            return web.json_response(result,headers=headers)
        if action == "discord":
            import bunker_discord
            return web.json_response(await bunker_discord.handle(host,account,g,uid,data),headers=headers)
        if action=="ideas":
            if not account:raise web.HTTPUnauthorized()
            return web.json_response(studio.ideas(uid,data,access.dev()==str(uid)),headers=headers)
        if action=="ops":
            if not account or access.dev()!=str(uid):raise web.HTTPForbidden()
            return web.json_response(await studio.ops(host,data),headers=headers)
        if action=="studio":
            key=data.get("gid")
            if not isinstance(key,str) or not re.fullmatch(r"[0-9]{1,20}",key):
                raise web.HTTPBadRequest(text="Выберите сервер Discord.")
            if account:
                if not any(str(n)==key for n,_,_ in account["guilds"]):raise web.HTTPForbidden()
            elif not g or not manages(host,g,uid) or str(g.id)!=key or host.get_guild(g.id) is not g:
                raise web.HTTPForbidden()
            selected=host.get_guild(int(key))
            target=host.apps.get(int(key))
            if not selected or not target or not access.allowed(selected.id):raise web.HTTPForbidden()
            return web.json_response(await studio.studio(target,selected,uid,data),headers=headers)
        if action=="inbox":
            if not account:
                raise web.HTTPUnauthorized()
            return web.json_response(await access.inbox(host,uid,data,domain),headers=headers)
        if action=="request":
            if not account:
                raise web.HTTPUnauthorized()
            return web.json_response(await access.apply(host,uid,account,data,domain),headers=headers)
        if action=="developer":
            if not account or access.dev()!=str(uid):
                raise web.HTTPForbidden()
            if data.get('op')=='send_install':
                gid=access.field(data,'gid',20)
                access.check(re.fullmatch(r"[0-9]{15,20}",gid),"Неверный ID сервера.")
                ok=await access.send_install_link(host,gid)
                return web.json_response(dict(access.admin(host,{},sessions,accounts.accounts),delivery_ok=ok),headers=headers)
            if data.get('op')=='approve_send':
                gid=access.field(data,'gid',20)
                access.check(access.grant(gid)['status']=='pending','Заявка уже обработана.')
                access.decide(host,dict(data,status='active'))
                # Approval remains valid if a DM is blocked or OAuth is not configured.
                try:
                    ok=await access.send_install_link(host,gid)
                except web.HTTPException:
                    ok=False
                return web.json_response(dict(access.admin(host,{},sessions,accounts.accounts),delivery_ok=ok),headers=headers)
            if data.get('op')=='retry_dm':
                gid=access.field(data,'gid',20)
                access.check(access.grant(gid)['status']=='pending','Заявка уже обработана.')
                access.db().execute("UPDATE applications SET dm_next_retry=0 WHERE gid=? AND status='pending' AND dm_message_id IS NULL",(gid,))
                await access.retry_dev_requests(host,gid)
                return web.json_response(access.admin(host,{},sessions,accounts.accounts),headers=headers)
            if data.get('op')=='test_dm':
                import asyncio
                try:
                    target=host.get_user(int(access.dev())) or await asyncio.wait_for(host.fetch_user(int(access.dev())),6)
                    await asyncio.wait_for(target.send('BUNKER • Проверка личных сообщений разработчика.'),8)
                except Exception as exc:
                    raise web.HTTPBadRequest(text='Discord: '+type(exc).__name__+' '+str(getattr(exc,'code','')),headers=headers) from None
                return web.json_response({'ok':True},headers=headers)
            if data.get('op')=='hide_clan':
                gid=access.field(data,'gid',20)
                access.check(re.fullmatch(r"[0-9]{15,20}",gid) and access.clan_profile_get(gid),"Клан не найден.")
                access.db().execute("UPDATE clan_profiles SET is_public=0,updated=? WHERE gid=?",(int(time.time()),gid))
                access.log('Скрыта карточка клана · '+gid)
                return web.json_response({'ok':True},headers=headers)
            return web.json_response(access.admin(host,data,sessions,accounts.accounts),headers=headers)
        if action=="revoke":
            access.forget(sid)
            access.db().execute("DELETE FROM browsers WHERE uid=?",(str(uid),))
            for key,row in list(sessions.items()):
                if row[2]==uid:
                    sessions.pop(key,None)
                    accounts.accounts.pop(key,None)
            return web.json_response({},headers=headers)
        if action=="clan-profile":
            gid=data.get("gid")
            if data.get("op")=="save":
                if not gid or not re.fullmatch(r"[0-9]{15,20}",str(gid)):
                    raise web.HTTPBadRequest(text="Неверный ID сервера.")
                g=host.get_guild(int(gid))
                if not g or not manages(host,g,uid) or not access.allowed(g.id):
                    raise web.HTTPForbidden()
                access.check(data.get('edit_revision')==access.clan_revision(access.clan_profile_get(gid)),
                             'Карточка изменилась. Откройте её заново перед сохранением.')
                result=access.clan_profile_save(str(gid),str(uid),data,host)
                result['edit_revision']=access.clan_revision(access.clan_profile_get(gid))
                return web.json_response(result,headers=headers)
            raise web.HTTPBadRequest(text="Неверная операция.")
        if action=="clan-apply":
            if not account:
                raise web.HTTPUnauthorized()
            import bunker_recruitment as recruitment
            clan_gid=data.get("clan_gid")
            if data.get("op")=="form":
                return web.json_response(recruitment.form(host,clan_gid,str(uid)),headers=headers)
            access.check(data.get("op")=="submit","Откройте актуальную анкету клана.")
            return web.json_response(await recruitment.submit(host,clan_gid,str(uid),account.get("name",""),data),headers=headers)
        if action=="clan-applications":
            if not account and not (g and manages(host,g,uid)):
                raise web.HTTPUnauthorized()
            clan_gid=data.get("clan_gid")
            return web.json_response(access.clan_applications_list(clan_gid,str(uid),host,data.get("archive")),headers=headers)
        if action=="clan-decide":
            if not account and not (g and manages(host,g,uid)):
                raise web.HTTPUnauthorized()
            app_id=data.get("id")
            status=data.get("status")
            reason=data.get("reason","")
            return web.json_response(access.clan_ticket_decide(app_id,str(uid),status,reason,host),headers=headers)
        if action=="clan-auto-add":
            if not account:
                raise web.HTTPUnauthorized()
            gid=data.get("gid")
            name=data.get("name","")
            member_count=data.get("member_count",0)
            if not gid or not re.fullmatch(r"[0-9]{15,20}",str(gid)):
                raise web.HTTPBadRequest(text="Неверный ID сервера.")
            g=host.get_guild(int(gid))
            if not g or not manages(host,g,uid) or not access.allowed(g.id):
                raise web.HTTPForbidden()
            return web.json_response(access.clan_auto_add(host,gid,g.name,member_count),headers=headers)
        if action=="clan-top-all":
            if not account or access.dev()!=str(uid):
                raise web.HTTPForbidden()
            limit=data.get("limit",50)
            return web.json_response(access.clan_top_all(limit,host),headers=headers)
        if action=="clan-set-online":
            if not account:
                raise web.HTTPUnauthorized()
            gid=data.get("gid")
            if not gid or not re.fullmatch(r"[0-9]{15,20}",str(gid)):
                raise web.HTTPBadRequest(text="Неверный ID сервера.")
            g=host.get_guild(int(gid))
            if not g or not manages(host,g,uid) or not access.allowed(g.id):
                raise web.HTTPForbidden()
            profile=access.clan_sync_profile(host,str(gid))
            return web.json_response(profile or {"ok":True},headers=headers)
        if action=="servers":
            if not account:
                raise web.HTTPUnauthorized()
            return web.json_response(accounts.directory(host,account,uid),headers=headers)
        if action in ("choose","profile","notify"):
            gid=data.get("gid")
            if not account or not any(str(n)==gid for n,_,_ in account["guilds"]):
                raise web.HTTPForbidden()
            selected=host.get_guild(int(gid))
            target=host.apps.get(int(gid))
            if not access.allowed(int(gid)) or not selected or not target or not selected.get_member(uid):
                raise web.HTTPForbidden()
            if action=="choose":
                if not manages(host,selected,uid):
                    raise web.HTTPForbidden()
                sessions[sid]=(expiry,selected,uid)
                return web.json_response({},headers=headers)
            if action=="notify":
                key=data.get("key")
                if not isinstance(key,str) or key not in target.wizard.prefs or type(data.get("enabled")) is not bool:
                    raise web.HTTPBadRequest()
                if target.busy or target.lock.locked() or "rebuild" in target.s:
                    raise web.HTTPConflict()
                old=target.s.get("dm_settings",{})
                target.s["dm_settings"]={**old,str(uid):{**old.get(str(uid),{}),key:data["enabled"]}}
                try:
                    target.db.save()
                except Exception:
                    target.s["dm_settings"]=old
                    raise
            if action == "profile":
                profile = bunker_player.web_view(target, selected, uid, data)
                result = accounts.personal(target, selected, uid)
                result["player"] = profile
                return web.json_response(result, headers=headers)
            return web.json_response(accounts.personal(target,selected,uid),headers=headers)
        if not g:
            raise web.HTTPUnauthorized()
        if action!="state" and data.get("gid")!=str(g.id):
            raise web.HTTPConflict()
        if not access.allowed(g.id):
            raise web.HTTPForbidden()
        b = host.apps.get(g.id)
        if not b or not manages(host,g,uid) or getattr(b,"bot",None) and b.bot.get_guild(g.id) is not g:
            sessions.pop(sid,None)
            raise web.HTTPForbidden()
        s, ac = b.s, b.access8
        access.refresh_expired(b,g.id)
        rev = s.get("rev8",0)
        if action=="tournaments":
            return web.json_response(await b.cup_control.web_action(b,g,uid,data),headers=headers)
        if action=='installation':
            return web.json_response(await bunker_setup.handle(b,g,uid,data),headers=headers)
        if action=='panel-style':
            import bunker_panel_studio
            return web.json_response(await bunker_panel_studio.handle(b,g,uid,data),headers=headers)
        if action=="hub":
            import bunker_hub
            try:
                return web.json_response(await bunker_hub.handle(b,g,uid,data),headers=headers)
            except ValueError as err:
                raise web.HTTPBadRequest(text=str(err))
        if action=="announce":
            import discord as d
            title,body,color,channel_id=(data.get(k) for k in ("title","body","color","channel"))
            if not all(isinstance(v,str) for v in (title,body,color,channel_id)):
                raise web.HTTPBadRequest()
            if not (0<len(title.strip())<=120 and 0<len(body.strip())<=2000 and re.fullmatch("#[0-9a-fA-F]{6}",color)
                    and re.fullmatch("[0-9]{1,20}",channel_id)):
                raise web.HTTPBadRequest(text="Проверьте заголовок, текст, цвет и канал.")
            ch=g.get_channel(int(channel_id))
            if not ch or ch.type!=d.ChannelType.text or ch.id==s["channels"].get("обновления"):
                raise web.HTTPForbidden()
            perm=ch.permissions_for(g.me)
            if not (perm.view_channel and perm.send_messages and perm.embed_links):
                raise web.HTTPBadRequest(text="Боту нужны права на просмотр, отправку и встроенные ссылки.")
            if getattr(b,"busy",False) or s.get("rebuild") or time.monotonic()<getattr(b,"next_announcement",0):
                raise web.HTTPConflict()
            embed=d.Embed(title=title.strip(),description=body.strip(),colour=int(color[1:],16))
            for field in announcement_fields(data.get("fields",[])):
                embed.add_field(name=field["name"].strip(),value=field["value"].strip(),inline=field["inline"])
            b.next_announcement=time.monotonic()+10
            try:
                await ch.send(embed=embed,
                              allowed_mentions=d.AllowedMentions.none())
            except d.HTTPException:
                raise web.HTTPBadRequest(text="Discord не подтвердил отправку. Проверьте канал.")
            b.health8.log(b,g,uid,"Объявление из панели",str(ch.id))
            return web.json_response({},headers=headers)
        if action=="overview":
            return web.json_response(accounts.overview(b,g),headers=headers)
        if action=="steam":
            actor=g.get_member(uid)
            if not actor or not manages(host,g,uid):
                raise web.HTTPConflict()
            return web.json_response(dict(url=portal.issue(g,actor,lambda: manages(host,g,uid))),headers=headers)
        if action in ("toggle","save","diagnostics"):
            if data.get("rev") != rev or getattr(b,"busy",False) or "rebuild" in s or (action!="diagnostics" and getattr(b,"lock",None) and b.lock.locked()):
                raise web.HTTPConflict()
            if action == "diagnostics":
                return web.json_response(b.health8.inspect(b,g),headers=headers)
            if action == "toggle":
                name = data.get("name")
                if not isinstance(name,str) or name not in ac.modules:
                    raise web.HTTPBadRequest()
                if name in getattr(ac,"blocked",set()):
                    raise web.HTTPBadRequest(text="Модуль недоступен по тарифу. Обратитесь к 1lement.")
                if name in s.get("installation_disabled",()):
                    raise web.HTTPBadRequest(text="Сначала подключите раздел через мастер установки.")
                patch = dict(disabled8={**s.get("disabled8",{}),name:ac.enabled(s,name)})
                label = ac.modules[name]
            else:
                if "sections" in data:
                    if getattr(b,"answers76",None) and b.answers76.cases.locked():
                        raise web.HTTPConflict()
                    patch = config_api.batch(b,g,data)
                    label = ", ".join(data["sections"])
                else:
                    patch = config_api.changes(b,g,data)
                    label = data["group"]
            if s.get('wizard04') and 'disabled8' in patch and patch['disabled8']!=s.get('disabled8',{}):
                raise web.HTTPBadRequest(text="Используйте мастер установки.")
            bunker_setup.stage_modules(b,g,patch)
            config_api.commit(b,g,uid,patch,label)
            if {"roles","action_roles"} & patch.keys():
                import bunker_roles
                bunker_roles.refresh(b,g)
            if patch.get("module_pending"):
                await bunker_setup.apply_modules(b,g,uid)
        elif action != "state":
            raise web.HTTPNotFound()
        return web.json_response(dict(gid=str(g.id),oauth=bool(account),guild=g.name, members=g.member_count,rev=s.get("rev8",0),plan=access.plan(g.id)['name'],
            icon=str(g.icon.url) if getattr(g,"icon",None) else None,
            wizard=bunker_setup.describe(b,g),steam=bool(portal.read(g.id)), **config_api.snapshot(b,g), modules=[[k,v,bool(ac.enabled(s,k))] for k,v in ac.modules.items()]),headers=headers)

    for path in ("/","/team","/clan","/ideas","/demo","/docs","/inbox","/about","/developer","/account","/panel","/servers","/status","/updates","/ui/{asset}","/clan-top","/clan-profile","/clan-apply","/apply-bot","/players","/rust-tools","/spectator"):
        app.router.add_get(path,static)
    app.router.add_get("/static/video/{file}",media.video)
    app.router.add_get("/discord",static)
    app.router.add_get("/demo-classic",static)
    app.router.add_post("/api/{action:discord}",api)
    app.router.add_get("/api/{action:state}",api)
    app.router.add_get("/api/{action:clan-top|clan-top-active}",api)
    app.router.add_post("/api/{action:studio|ops|ideas|clan|login|logout|request|inbox|developer|revoke|servers|choose|profile|notify|hub|announce|overview|toggle|steam|save|diagnostics}",api)
    app.router.add_post("/api/{action:clan-profile|clan-top|clan-apply|clan-applications|clan-decide}",api)
    app.router.add_post("/api/{action:clan-auto-add|clan-top-active|clan-top-all|clan-set-online}",api)
    app.router.add_post("/api/{action:players|player-ad|wipe-ready|system-health|player-moderate|analytics-export}",api)
    app.router.add_post('/api/{action:installation}',api)
    app.router.add_post('/api/{action:tournaments}',api)
    app.router.add_post('/api/{action:directory|directory-reports}',api)
    app.router.add_post('/api/{action:panel-style}',api)
