"""Chromium admission test using the real tournament controller and an isolated guild."""
import asyncio
import os
import shutil
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit
from playwright.async_api import async_playwright,expect
from tests.test_arena8 import fixture, launch

BASE="https://bunker.test"
UI=Path(__file__).resolve().parents[1]/"bunker_ui"


async def run():
    b,g=await fixture("browser")
    state={}
    errors=[]
    async def serve(route):
        path=urlsplit(route.request.url).path
        if path.startswith("/ui/"):
            return await route.fulfill(path=UI/Path(path).name)
        if path in ("/panel","/demo","/","/docs"):
            return await route.fulfill(path=UI/"index.html")
        if path=="/api/tournaments":
            value=route.request.post_data_json
            result=await b.cup_control.web_action(b,g,g.owner_id,value)
            return await route.fulfill(json=result)
        return await route.fulfill(json={"/api/state":state,"/api/home-content":{"winter":False},
                                         "/api/status":{"ready":True}}.get(path,{}))

    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.environ.get("BUNKER_CHROMIUM") or shutil.which("chromium"))
        page=await browser.new_page(viewport={"width":1440,"height":920},service_workers="block",reduced_motion="reduce")
        page.set_default_timeout(4700)
        await page.route("**/*",serve)
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.on("dialog",lambda d:d.accept())
        await page.goto(BASE+"/demo")
        state.update(await page.evaluate("async()=>await api('state')"))
        state.update(demo=False,gid=str(g.id),guild="Academy",rev=1)
        async def panel():
            await page.goto(BASE+"/panel?section=tournaments")
            await page.locator(".arena-panel").wait_for()
        def btn(name):
            return page.get_by_role("button",name=name,exact=True)
        async def fits():
            assert await page.evaluate("document.documentElement.scrollWidth<=innerWidth"),page.url
        await panel()
        await btn("Создать турнир").click()
        await page.locator('dialog input[name=name]').fill("Кубок")
        await page.locator('dialog input[name=info]').fill("Финал")
        await btn("Открыть регистрацию").click()
        await expect(page.locator(".cup-banner")).to_contain_text("Кубок")
        await btn("Отменить турнир").click()
        await expect(page.locator(".cup-banner")).to_contain_text("Отменён")
        with patch.object(b.arena.render_budget,"render",AsyncMock(return_value=b"gif")):
            c=await launch(b,g,8)
        for width in (360,390,768,1024,1080,1440):
            await page.set_viewport_size(dict(width=width,height=920))
            await page.goto(BASE+"/")
            mobile=page.locator(".nav-toggle")
            if await mobile.is_visible():
                await mobile.click()
            await btn("Ещё").click()
            await expect(page.locator("#extra-links a")).to_have_count(5)
            await expect(page.locator("#extra-links")).to_be_visible()
            await fits()
            await page.keyboard.press("Escape")
            await expect(page.locator("#extra-links")).to_be_hidden()
            await expect(page.locator(".nav-apply")).to_be_visible()
            if os.environ.get("ARENA_PREVIEWS") and width in (390,1440):
                await btn("Ещё").click()
                await page.screenshot(path=os.environ["ARENA_PREVIEWS"]+f"/nav{width}.png")
            await panel()
            await expect(page.locator("button.cup-match")).to_have_count(4)
            await fits()
            if os.environ.get("ARENA_PREVIEWS") and width in (390,1440):
                await page.screenshot(path=os.environ["ARENA_PREVIEWS"]+f"/cup{width}.png")
            await page.locator("button.cup-match").first.click()
            await expect(btn("Победа")).to_have_count(2)
            await fits()
            await page.keyboard.press("Escape")
        await page.locator("button.cup-match").first.click()
        await btn("Победа").first.click()
        await expect(btn("Отменить последний результат")).to_be_visible()
        assert len(c["history"])==1
        await btn("Отменить последний результат").click()
        await expect(page.locator("button.cup-match")).to_have_count(4)
        await btn("Пауза").click()
        await expect(btn("Продолжить")).to_be_visible()
        await btn("Продолжить").click()
        await expect(page.locator("button.cup-match")).to_have_count(4)
        await btn("Отменить турнир").click()
        await expect(page.locator(".cup-banner")).to_contain_text("Отменён")
        with patch.object(b.arena.render_budget,"render",AsyncMock(return_value=b"gif")):
            await b.cup_control.service(b,g)
            await page.set_viewport_size(dict(width=390,height=844))
            await panel()
            await btn("Создать турнир").click()
            await page.locator('dialog input[name=name]').fill("Кубок 3×3")
            await page.locator('dialog input[name=info]').fill("BO3")
            await page.locator('dialog input[name=size]').fill("2")
            await page.locator('dialog select[name=teamSize]').select_option("3")
            await page.locator('dialog select[name=bestOf]').select_option("3")
            await page.locator('dialog select[name=checkin]').select_option("yes")
            await page.locator('dialog input[name=reserve]').fill("1")
            await page.locator('.cup-judges select').select_option("12")
            await page.locator('.cup-prizes summary').click()
            await page.locator('dialog input[name=bp]').fill("50")
            await fits()
            await btn("Открыть регистрацию").click()
            await expect(page.locator(".cup-banner")).to_contain_text("Кубок 3×3")
            c=b.s["cup"]
            assert c["judges"]==["12"] and c["checkin"] and c["rewards"]["bp"]==50
            import time
            c["start"]=int(time.time())+150
            for i in range(1,8):
                for op in (["join"] if i==1 else ["join","ready"]):
                    b.cup_control.operate(b,g,c,i,"Игрок "+str(i),[c["id"],op],False)
            c["start"]=1
            await b.cup_control.service(b,g)
            await panel()
            await expect(page.locator(".cup-banner")).to_contain_text("Командные")
            await expect(page.locator(".arena-panel")).to_contain_text("Из резерва")
            await fits()
            await btn("Настройки").click()
            await expect(page.locator('dialog select[name=teamSize]')).to_be_disabled()
            await btn("Сохранить настройки").click()
            for i in range(2):
                await page.locator("button.cup-match").first.click()
                await expect(page.locator("dialog[open]")).to_contain_text("Счёт "+str(i)+":0")
                await btn("Победа в игре").first.click()
                await expect(page.locator("dialog[open]")).to_have_count(0)
            await expect(page.locator(".cup-banner")).to_contain_text("Чемпион")
            await fits()
            assert len(c["paid"])==3
        assert not errors,errors
        await browser.close()
        b.db.db.close()
    print("OK • Navigation, cup creation, cancellation, bracket, result, undo, pause, 360–1440 px")


if __name__=="__main__":
    asyncio.run(run())
