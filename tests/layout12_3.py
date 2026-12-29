"""Offline Chromium checks for the new binding workbench, catalogue and wipe panels."""
import os
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

ASSETS = Path(__file__).resolve().parents[1] / "bunker_ui"
BASE = "https://bunker.test"
GID = "123456789012345678"
output = Path(sys.argv[1]) if len(sys.argv) > 1 else None
state = {}
errors = []
profile = dict(gid=GID, name="Redoubt", tag="RD", is_public=False, available=True,
               recruiting=1, description="Организованный состав Rust", edit_revision="draft")
wipe = dict(wipe=int(time.time())+3600, revision=3, guildRev=4,
            plan=dict(server="Rust Main EU", description="Стартовый план клана", progress=25),
            history=[], counts=dict(yes=5, maybe=2, no=1), roles={"Комбат": 2},
            professions=["Комбат", "Универсал"], roster=[], assignees=[], servers=[],
            publication=dict(channel="123456789012345679", name="вайпы", ready=True, last=None))
sent = []
discord_roles = [dict(id=str(100+i), name=name, color="#ff8049" if i==0 else "#000000", edit=True,
                      overwrite=True, permissions=["view_channel"])
                 for i,name in enumerate(["Лидер", "Основа MT", "Рекрут", "Свободная роль", "Гость", "Коллер"])]
discord_channels = [dict(id=str(200+i), name=name, type="text") for i,name in enumerate(["сборы","вайпы","клан","новости"])]


def serve(route):
    req = route.request
    path = urlsplit(req.url).path
    if path.startswith("/ui/"):
        return route.fulfill(path=ASSETS/Path(path).name)
    if path.startswith("/api/"):
        body = req.post_data_json if req.method=="POST" else {}
        if path=="/api/clan-profile":
            if body.get("op")=="save":
                profile.update(body)
                profile["edit_revision"]="saved"
                return route.fulfill(json=dict(is_public=profile["is_public"],edit_revision="saved",rev=5))
            return route.fulfill(json=profile)
        if path=="/api/wipe-ready":
            if body.get("op")=="publish":
                sent.append(body)
                wipe["publication"]["last"]=dict(message="999",revision=3,published=int(time.time()))
                return route.fulfill(json=dict(ok=True,tracked=True))
            return route.fulfill(json=wipe)
        if path=="/api/hub":
            return route.fulfill(json=dict(config=dict(cooldown=24),staff={},applications=[dict(id="D1",name="Active Discord",summary="Проверка",signal="На рассмотрении",closed=False,poll=[])],
                                           application_archive=[dict(id="D2",name="Archived Discord",summary="Анкета",signal="Закрыто",closed=True,poll=[],finished=int(time.time()))]))
        if path=="/api/clan-applications":
            return route.fulfill(json=[dict(id=2,applicant_name="Archived Web",message="Анкета",status="rejected",reason="Тест")] if body.get("archive") else
                                 [dict(id=1,applicant_name="Active Web",message="Анкета",status="pending")])
        if path=="/api/clan-apply":
            if body.get("op")=="form":
                return route.fulfill(json=dict(revision="test",min_age=18,min_hours=1000,enforce_age=True,blockvac=False,cooldown=24,pending=False,cooldown_until=0,
                    questions=[dict(title="Опыт рейдов",kind="number",required=True),dict(title="О себе",kind="long",required=True)]))
            sent.append(body)
            return route.fulfill(json=dict(ok=True,id=42))
        if path=="/api/me":
            return route.fulfill(json=dict(oauth=True,uid="123456789012345679",name="Owner",guilds=[]))
        if path=="/api/discord":
            if body["op"]=="index":
                return route.fulfill(json=dict(roles=discord_roles,channels=discord_channels,
                    basic=["view_channel","send_messages"],permissions=["manage_roles","manage_channels"]))
            return route.fulfill(json=dict(values={"view_channel":True,"send_messages":None,"attach_files":False}))
        return route.fulfill(json={"/api/state":state,"/api/home-content":{"winter":False},
                                   "/api/clan-top":[profile] if profile["is_public"] else []}.get(path,{}))
    if path in ["/","/demo","/panel","/clan-top","/clan-apply","/rust-tools"]:
        return route.fulfill(path=ASSETS/"index.html")
    return route.fulfill(status=404,body="")


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url


def snap(page, name):
    if output:
        page.screenshot(path=output/("HUD12-3-"+name+".png"), full_page=True)


with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("BUNKER_CHROMIUM") or shutil.which("chromium"))
    page=browser.new_page(viewport=dict(width=1440,height=1000),service_workers="block",reduced_motion="reduce")
    page.set_default_timeout(5000)
    page.route("**/*",serve)
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("dialog",lambda dialog:dialog.accept())
    page.goto(BASE+"/demo")
    state.update(page.evaluate("async()=>await api('state')"))
    state.update(demo=False,gid=GID,guild="MT • BUNKER",
                 access_warnings=["УВЕДОМЛЕНИЯ · Роль Гость · Просмотр канала: разрешено → запрещено"],
                 role_attention=[])
    state["config"]["modules"]["wipe_center"]=True
    state["wizard"]["report"]="Готово • "+" · ".join("Использовать • роль "+str(i) for i in range(120))
    state["config"]["bindings"]={
        name:dict(primary=str(100+i) if i<3 else "",extra=[])
        for i,name in enumerate(["Лидер","Основа","Рекрут","Тех. администратор","Гость","Рейд-лидер","Билдер","Пилот"])}
    state["pools"]["roles"]=[[r["id"],r["name"]] for r in discord_roles]
    state["pools"]["recognition"]=state["pools"]["roles"]
    state["config"]["channels"]={"сборы":"200","вайпы":"201","вступить-в-клан":""}
    state["choices"]["channels"]={k:"text" for k in state["config"]["channels"]}
    state["pools"]["text"]=[[c["id"],c["name"]] for c in discord_channels]

    def open_section(section):
        page.goto(BASE+"/panel?section="+section)
        page.locator('form[data-section="'+section+'"]').wait_for()

    open_section("roles")
    page.locator('.binding-nav-item[data-binding-key="Основа"]').click()
    expect(page.locator(".binding-detail-head")).to_contain_text("Основа / Мейн стак")
    assert not page.locator(".compact-changes p").is_visible()
    page.locator(".compact-changes summary").click()
    assert page.locator(".compact-changes p").is_visible()
    page.locator(".compact-changes summary").click()
    page.locator(".binding-content .find-box").fill("Свободная")
    assert page.locator(".binding-objects .binding-object").count()==1
    page.get_by_role("button",name="Привязать",exact=True).click()
    assert page.locator(".binding-bound").get_by_text("Свободная роль").is_visible()
    page.get_by_role("button",name="Сделать основной",exact=True).click()
    assert "Свободная роль" in page.locator(".binding-bound .is-primary").inner_text()
    check_width(page);snap(page,"roles-desktop")
    page.locator("main>.dock button").first.click()
    for w in [390,768,1024,1440]:
        page.set_viewport_size(dict(width=w,height=1000));open_section("roles")
        page.locator(".binding-nav-item").first.wait_for()
        check_width(page)
        if w==390:snap(page,"roles-mobile")
    open_section("channels")
    page.locator('.binding-nav-item[data-binding-key="вайпы"]').click()
    assert page.locator(".binding-bound").get_by_text("вайпы",exact=True).is_visible()
    check_width(page);snap(page,"channels")
    open_section("overwrites")
    page.locator(".permission-row").first.wait_for()
    row=page.locator(".permission-row").first
    row.get_by_role("button",name="Запретить").click()
    assert row.get_by_role("button",name="Запретить").get_attribute("aria-pressed")=="true"
    check_width(page);snap(page,"permissions")
    open_section("clanprofile")
    page.get_by_role("button",name="Сохранить и опубликовать",exact=True).first.click()
    page.get_by_text("Карточка опубликована и доступна в топе.",exact=True).wait_for()
    check_width(page);snap(page,"clan")
    open_section("wipe_center")
    page.locator(".wipe-publish summary").click()
    assert not sent
    page.locator(".wipe-publish textarea").fill("Подготовиться к старту")
    assert "Подготовиться к старту" in page.locator(".wipe-preview").inner_text()
    check_width(page);snap(page,"wipe")
    page.get_by_role("button",name="Опубликовать через вебхук").click()
    page.get_by_role("link",name="Открыть в Discord").wait_for()
    page.locator(".wipe-publish summary").click()
    page.get_by_role("button",name="Обновить сообщение через вебхук").wait_for()
    assert len(sent)==1 and sent[0]["confirm"]
    open_section("modules")
    report=page.locator(".installation-report").first
    expect(report).to_be_visible()
    assert not report.locator(".installation-report-body").is_visible()
    report.locator("summary").click()
    assert report.locator(".installation-report-body").evaluate("n=>n.scrollHeight>n.clientHeight")
    report.locator("summary").click()
    snap(page,"modules")
    open_section("recruit")
    expect(page.get_by_text("Active Web",exact=False)).to_be_visible()
    assert not page.get_by_text("Archived Web",exact=False).count()
    open_section("recruit_archive")
    expect(page.get_by_text("Archived Web",exact=False)).to_be_visible()
    expect(page.get_by_text("Archived Discord",exact=False)).to_be_visible()
    assert not page.get_by_text("Active Discord",exact=False).count()
    check_width(page);snap(page,"recruit-archive")
    page.goto(BASE+"/clan-apply?gid="+GID)
    page.get_by_label("Игровой ник").fill("Кандидат")
    page.get_by_label("Возраст",exact=True).fill("19")
    page.get_by_label("Часы в Rust или ссылка на Steam").fill("1200")
    page.get_by_label("Опыт рейдов").fill("4")
    page.get_by_label("О себе").fill("Комбат")
    check_width(page);snap(page,"web-application")
    page.get_by_role("button",name="Отправить заявку").click()
    expect(page.get_by_text("Заявка отправлена",exact=True)).to_be_visible()
    assert sent[-1]["op"]=="submit" and sent[-1]["age"]==19
    page.goto(BASE+"/rust-tools")
    page.get_by_label("C4",exact=True).fill("2")
    expect(page.locator(".raid-target").filter(has_text="Деревянная стена").locator(".raid-target-result strong")).to_have_text("2")
    expect(page.locator(".raid-target").filter(has_text="Каменная стена").first.locator(".raid-target-result strong")).to_have_text("1")
    assert page.locator(".raid-target").count()==14
    check_width(page);snap(page,"raid")
    page.set_viewport_size(dict(width=390,height=900));check_width(page);snap(page,"raid-mobile")
    page.set_viewport_size(dict(width=1440,height=1000));page.goto(BASE+"/")
    # Default site season in this fixture is off. Turn it on and inspect
    # actual painted glyph pixels, with transparent gaps between letters.
    page.locator(".weather").click()
    page.get_by_text("Лёгкий снег",exact=True).click()
    page.keyboard.press("Escape")
    page.locator("#home-title .glyph-snow").wait_for(state="attached")
    page.wait_for_function("""()=>{const c=document.querySelector('#home-title .glyph-snow');return c&&c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((n,i)=>i%4===3&&n>180)}""")
    snap(page,"glyph-snow")
    assert not errors,errors
    browser.close()
    print("OK · roles, channels, permission segments, publication, module report, archive, form, raid, glyph snow, 390–1440 px")
