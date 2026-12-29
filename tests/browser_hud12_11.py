"""Offline Chromium smoke test using only synthetic server responses."""
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
UI=ROOT/"bunker_ui"
DOC=(UI/"index.html").read_text().replace("{{video_files}}","").replace("{{demo_url}}","")


def run():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
        context=browser.new_context(viewport={"width":1280,"height":900},service_workers="block")
        page=context.new_page()
        errors=[]
        requests=[]
        state={}
        cup=dict(gid="777",selfId="100",current=None,revision=0,enabled=True,
                 pending=[],members={"100":"Капитан"},tiers={"3":["Бронзовый",1],
                 "5":["Серебряный",2],"10":["Золотой",3],"25":["Легенда",4]},
                 tierThresholds={"3":3,"5":5,"10":10,"25":25},tierRevision=0,
                 title="Победитель",titleId="",winners=[],history=[],problem="")
        viewer=dict(name="Тестовая арена",phase="live",paused=False,start=1700000000,
                    teamSize=2,bestOf=3,count=8,labels={"p1":"Альфа","p2":"Бета",
                    "p3":"Гамма","p4":"Дельта"},rounds=[["p1","p2","p3","p4"],
                    ["p1","p3"],[None]],scores={"0.0":{"p1":2},"0.1":{"p3":2}},
                    bronzePair=["p2","p4"],bronzeWinner=None,bronzeEnabled=True,dq={})
        page.on("pageerror",lambda e: errors.append(str(e)))

        def intercept(route):
            u=urlparse(route.request.url)
            path=u.path
            if u.hostname!="bunker.test":
                route.abort()
            elif path.startswith("/ui/"):
                item=UI/path[4:]
                if item.is_file():
                    route.fulfill(status=200,body=item.read_bytes(),content_type=mimetypes.guess_type(item)[0] or "application/octet-stream")
                else:
                    route.fulfill(status=404,body="")
            elif path.startswith("/api/"):
                payload=route.request.post_data_json if route.request.method=="POST" else {}
                requests.append((path,payload))
                result={"/api/me":{"uid":"100","name":"Admin"},"/api/state":state,
                        "/api/tournaments":cup,"/api/spectator":viewer,
                        "/api/overview":{"runtime":{"connected":True,"database":True},"applications":2,"tickets":1,"log":[[1700000000,"Проверка"]]},
                        "/api/status":{"online":True},"/api/home-content":{}}.get(path,{})
                route.fulfill(status=200,content_type="application/json",body=json.dumps(result))
            elif path=="/sw.js":
                route.fulfill(status=404,body="")
            else:
                route.fulfill(status=200,content_type="text/html",body=DOC)

        page.route("**/*",intercept)
        page.goto("https://bunker.test/demo?section=xp")
        page.locator("form[data-section=xp]").wait_for()
        state.update(page.evaluate("demoFlow()('state')"))
        state.update(gid="777",demo=False,oauth=True)
        # A normal numeric config edit must show the old and new values and allow cancellation.
        field=page.locator("form[data-section=xp] input[type=number]").first
        old=field.input_value()
        field.fill(str(int(old)+1))
        page.get_by_role("button",name="Предпросмотр",exact=True).click()
        page.get_by_text("Проверка изменений",exact=True).wait_for()
        assert page.locator(".hud11-diff").inner_text().find("Будет: "+str(int(old)+1))>=0
        page.get_by_role("button",name="Продолжить редактирование").click()
        assert field.input_value()==str(int(old)+1)
        page.get_by_role("button",name="Сбросить",exact=True).click()
        assert field.input_value()==old

        page.goto("https://bunker.test/panel?section=tournaments")
        page.get_by_text("Создать турнир",exact=True).wait_for()
        page.get_by_role("button",name="Уведомления · 2").click()
        page.get_by_text("Новые заявки · 2").wait_for()
        page.get_by_text("Проверка",exact=True).wait_for()
        page.keyboard.press("Escape")
        page.get_by_role("button",name="Создать турнир",exact=True).click()
        page.locator("select[name=teamSize]").select_option("2")
        page.locator("select[name=captainTeams]").select_option("yes")
        page.locator("select[name=bronzeEnabled]").select_option("yes")
        page.keyboard.press("Escape")
        # The new settings form does not mutate data until an explicit submit.
        assert not any(payload.get("op")=="create" for _,payload in requests if payload)
        page.on("dialog",lambda dialog:dialog.accept())
        if page.locator("dialog[open]").count():
            page.keyboard.press("Escape")
        page.goto("https://bunker.test/spectator?g=777&cup=test&key=secret")
        page.get_by_text("Матч за третье место",exact=False).wait_for()
        assert page.get_by_text("Тестовая арена",exact=True).is_visible()
        assert not page.get_by_role("button",name="Дисквалификация").count()
        for width in (1280,390):
            page.set_viewport_size({"width":width,"height":800})
            page.wait_for_timeout(300)
            sizes=page.evaluate("({w:document.documentElement.clientWidth,s:document.documentElement.scrollWidth})")
            assert sizes["s"]<=sizes["w"]+2,sizes
        assert not errors,errors
        browser.close()
        print("OK · Chromium: preview/cancel/reset, notification center, tournament editor, spectator desktop/mobile")


if __name__=="__main__":
    run()
