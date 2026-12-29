"""Chromium offline. Exercise real panel scripts with a guild fixture."""
import os
from pathlib import Path
import shutil
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright,expect


ROOT=Path(__file__).resolve().parents[1]/"bunker_ui"
BASE="https://bunker.test"
state={}
saved=[]
errors=[]
runtime=dict(connected=True,ping=44,uptime=3630,last_sync=1777777777,database=True,stale=False,
             stopped=[],errors={},retry=[],pending=False,busy=False)


def serve(route):
    req=route.request
    path=urlsplit(req.url).path
    if path.startswith("/ui/"):
        return route.fulfill(path=ROOT/Path(path).name)
    if path in ("/panel","/demo"):
        return route.fulfill(path=ROOT/"index.html")
    if path=="/api/save":
        saved.append(req.post_data_json)
        if len(saved)==1:
            state["rev"]+=1
            return route.fulfill(status=409,body="Conflict")
        return route.fulfill(json=state)
    if path=="/api/diagnostics":
        return route.fulfill(json=["✅ Discord подключён","⚠️ Проверьте раздел мастера","❌ Каналы"])
    if path=="/api/overview":
        return route.fulfill(json=dict(runtime=runtime,days=[],log=[],upcoming=[],roster=[],tickets=0,applications=0,voice=0))
    return route.fulfill(json={"/api/state":state,"/api/home-content":{"winter":False}}.get(path,{}))


with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("BUNKER_CHROMIUM") or shutil.which("chromium"))
    page=browser.new_page(viewport=dict(width=1440,height=960),service_workers="block",reduced_motion="reduce")
    page.set_default_timeout(6000)
    page.route("**/*",serve)
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("dialog",lambda d:d.accept())
    page.goto(BASE+"/demo")
    state.update(page.evaluate("async()=>await api('state')"))
    state.update(demo=False,gid="123456789012345678",guild="Bunker",rev=1)
    state["wizard"].update(statuses={"hq":"Включён","events":"Нужны привязки"},wait=2)
    state["config"]["channels"]={"сборы":"200","вайпы":"201"}
    state["choices"]["channels"]={"сборы":"text","вайпы":"text"}
    state["pools"]["text"]=[["200","Alpha"],["201","Beta"]]
    def section(key):
        page.goto(BASE+"/panel?section="+key)
        page.locator("form[data-section="+key+"]").wait_for()
    def btn(title):
        return page.get_by_role("button",name=title,exact=True)
    def fits():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),page.url
    for width in (360,390,768,1440):
        page.set_viewport_size(dict(width=width,height=920))
        section("overview")
        expect(page.locator("form .runtime-summary")).to_contain_text("44 мс")
        fits()
        section("modules")
        expect(page.locator(".module-state").first).to_be_visible()
        page.locator(".module-grid06 input:not(:disabled)").first.click()
        fits()
        section("diagnostics")
        for _ in range(2):
            btn("Запустить проверку").click()
            expect(btn("Скачать отчёт")).to_have_count(1)
        expect(page.locator("form")).to_contain_text("Предупреждений · 1")
        fits()
    section("channels")
    page.get_by_text("Поменять назначения местами",exact=True).click()
    btn("сборы ↔ вайпы").click()
    btn("Сохранить").click()
    btn("Сравнить с сервером").click()
    expect(btn("Сравнить с сервером")).to_be_hidden()
    btn("Сохранить").click()
    page.wait_for_function("document.querySelector('.savebar.dock').hidden")
    assert [row["rev"] for row in saved]==[1,2]
    assert saved[1]["sections"]["channels"]=={"сборы":"201","вайпы":"200"}
    assert not errors,errors
    browser.close()
print("OK · live status, diagnostic refresh, module drafts, channel swap, 409 recovery, 360–1440 px")
