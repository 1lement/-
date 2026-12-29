"""Synthetic member only. Run python -m tests.browser_hud12_12 with Playwright Chromium."""
import asyncio
import os
from pathlib import Path
import sys

from aiohttp import web
from core import engine, progress
from tests.test_hud12_12 import USER, NOW, event, cup

UI = Path(__file__).resolve().parents[1] / "bunker_ui"


def app():
    server = web.Application()
    db = engine.Store(":memory:")
    db.s.update(season=engine.season(NOW), cup=cup(), events={"12":event()})
    p = db.user(USER)
    p.update(xp=5120, sec=27000, events=22, raids=9, contracts=12, bp=430, scrap=520, rep=9,
             joined12=NOW-148*86400, pins12=["radio","assault","champ"], title12="champ")
    engine.daily(p,NOW).update(msg=14,voice=2700,event=1,raid=1,done=[1,2])
    db.pay(USER, "Контракт", 5, 25, 30)
    db.online.add(USER)
    progress.rewards(db,NOW)

    async def close(_):
        db.db.close()

    async def page(_):
        html=(UI/"index.html").read_text().replace("{{video_files}}","").replace("{{demo_url}}","")
        return web.Response(text=html,content_type="text/html")

    async def api(request):
        key=request.match_info["key"]
        if key=="me":
            return web.json_response(dict(uid=USER,name="Север",oauth=True))
        if key=="servers":
            return web.json_response(dict(guilds=[dict(id="777",name="Тестовый клан",ready=True,
                                                      installed=True,status="active",count=26)]))
        if key=="profile":
            data=await request.json()
            if "op" in data:
                try:
                    progress.apply(db,USER,data["op"],data["choice"],data["rev"],data["today"],
                                   NOW,member_name=lambda u:"Напарник")
                except ValueError as exc:
                    raise web.HTTPConflict(text=str(exc)) from exc
            d=progress.snapshot(db.s,USER,NOW,member_name=lambda u:"Напарник")
            d.update(log=True,equip=True,avatar="")
            return web.json_response(dict(player=d, stats=p, guild="Тестовый клан",
                    name="Север", roles=["Основа","Рейд-лидер"], plan="Basic",prefs=[]))
        if key in ("home-content","status"):
            return web.json_response({})
        raise web.HTTPForbidden()

    server.on_cleanup.append(close)
    server.router.add_get("/servers",page)
    server.router.add_route("*","/api/{key}",api)
    server.router.add_static("/ui/",UI)
    return server


async def run():
    from playwright.async_api import async_playwright
    from aiohttp.test_utils import TestServer
    async with TestServer(app()) as server, async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or None)
        try:
            page=await browser.new_page(service_workers="block")
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            await page.goto(str(server.make_url("/servers#profile")))
            await page.get_by_role("button",name="Мой профиль",exact=True).click()
            area=page.locator(".p12")
            await area.wait_for()
            for width in (1280,390,320):
                await page.set_viewport_size(dict(width=width,height=850))
                for label in ("Обзор","Награды","Оформление","История","Кошелёк"):
                    await area.get_by_role("button",name=label,exact=True).click()
                    assert await area.evaluate("(n)=>n.scrollWidth<=n.clientWidth+1"), (width,label)
            assert not errors, errors
            print("OK · 5 вкладок, ширина 1280, 390 и 320")
        finally:
            await browser.close()


if __name__=="__main__":
    if "--preview" in sys.argv:
        web.run_app(app(),host="127.0.0.1",port=18764)
    else:
        asyncio.run(run())
