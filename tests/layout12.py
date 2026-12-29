"""Chromium offline UI tests. No network, tokens, cookies or production data."""
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
import shutil
import sys
import os

assets=Path(__file__).resolve().parents[1]/'bunker_ui'
output=Path(sys.argv[1]) if len(sys.argv)>1 else None
base='https://bunker.test'
errors=[]
state={}
site={'winter':True}
overview=dict(center=dict(name='Redoubt',online=4,rooms=3,active=2,alarms=1,cup=None,
    bot=True,db=True,bindings=7,missing=[],modules=['Клан','Поддержка'],wipe=None),
    log=[],roster=[[str(i),'Игрок '+str(i),i*2] for i in range(8)],
    upcoming=[],days=[['2026-12-'+str(i).zfill(2),i,30*i] for i in range(1,31)],
    applications=1,tickets=0,voice=2)
def serve(route):
    req=route.request
    path=urlsplit(req.url).path
    if path.startswith('/ui/'):
        return route.fulfill(path=assets/Path(path).name)
    if path.startswith('/api/'):
        data=req.post_data_json if req.method=='POST' else {}
        if path=='/api/save':
            return route.fulfill(status=503,body='offline')
        if path=='/api/hub' and data.get('op')=='person':
            return route.fulfill(json=dict(avatar='/ui/brand.svg',roles=[],cases=[],stats=dict(bp=5,xp=7,scrap=0,events=1,miss=0),jobs=['Техник'],changes=[],log=[],note=''))
        return route.fulfill(json={
            '/api/home-content':site,'/api/state':state,'/api/overview':overview,'/api/hub':dict(config={},memberList=[['123','Участник']],staff={},applications=[]),
            '/api/clan-applications':[dict(id=1,message='Заявка на тестовом сервере',status='pending')],
            '/api/studio':dict(rules=[],channels=[]),'/api/clan-profile':dict(name='Redoubt'),
            '/api/status':dict(online=False),'/api/updates':[]
        }.get(path,{}))
    if path in ['/','/demo','/panel']:
        return route.fulfill(path=assets/'index.html')
    return route.fulfill(status=404,body='')
def shot(name):
    if output:
        page.screenshot(path=output/('BUNKER-'+name+'.png'))
def fits():
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),page.url
def text(s):
    return page.get_by_text(s,exact=True).first
def section(k):
    page.locator('aside a[data-key="'+k+'"]').click()
    page.locator('form[data-section="'+k+'"]').wait_for()
def init_panel():
    state.update(page.evaluate("async()=>await api('state')"))
    state['demo']=False
    state['config']['modules']['wipe_center']=True
    page.goto(base+'/panel?section=overview')
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('BUNKER_CHROMIUM') or shutil.which('chromium'))
    page=browser.new_page(viewport=dict(width=1440,height=920),service_workers='block',reduced_motion='reduce')
    page.set_default_timeout(5000)
    page.route('**/*',serve)
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('dialog',lambda dialog: dialog.accept())
    page.goto(base+'/')
    page.locator('.snowfall').wait_for()
    fits();shot('winter')
    assert page.locator('.snowfall').evaluate("c=>getComputedStyle(c).pointerEvents==='none'")
    moving="""async c=>{
        const a=c.toDataURL()
        await new Promise(resolve=>setTimeout(resolve,260))
        return c.toDataURL()!==a
    }"""
    assert not page.locator('.snowfall').evaluate(moving)
    page.emulate_media(reduced_motion='no-preference')
    page.wait_for_function("!document.body.classList.contains('still57')")
    assert page.locator('.snowfall').evaluate(moving)
    page.locator('.shortcuts06 a').first.hover()
    page.wait_for_function("document.querySelector('.shortcuts06 a').style.getPropertyValue('--beam-x')")
    page.emulate_media(reduced_motion='reduce')
    page.locator('.weather').click()
    text('Метель').click()
    page.locator('.season [role=switch]').last.click()
    assert not page.locator('.garland').is_visible()
    text('Как на сайте').click()
    assert page.locator('.garland').is_visible()
    text('Обычное оформление').click()
    assert not page.locator('.snowfall').is_visible()
    page.keyboard.press('Escape');page.reload()
    assert not page.locator('.snowfall').is_visible()
    site['winter']=False
    page.reload()
    page.locator('.weather').click();text('Снегопад').click()
    page.keyboard.press('Escape')
    page.goto(base+'/demo')
    assert page.locator('.snowfall').is_visible()
    page.locator('.weather').click();text('Как на сайте').click()
    page.locator('.snowfall').wait_for(state='hidden')
    page.keyboard.press('Escape')
    site['winter']=True
    page.reload();page.locator('.snowfall').wait_for()
    page.locator('.module-grid06').wait_for()
    shot('modules')
    group=page.locator('aside .nav-group>button').first
    group.click()
    page.reload()
    page.locator('.module-grid06').wait_for()
    assert group.get_attribute('aria-expanded')=='false'
    group.click()
    page.keyboard.press('Control+k')
    assert not errors,errors
    page.locator('.palette input').fill('анкета кандидата')
    page.keyboard.press('Enter')
    text('Настроить вопрос').click()
    f=page.locator('.drawer input[type=text]')
    f.fill('Ваш стиль игры?')
    assert 'Ваш стиль игры?' in page.locator('.drawer .live-content').inner_text()
    text('В черновик').click()
    page.locator('main>.dock button.primary').click()
    page.locator('main>.dock').wait_for(state='hidden')
    assert 'Ваш стиль игры?' in page.locator('form .live-content').inner_text()
    section('greetings')
    page.locator('textarea').first.fill('Привет, {user}!')
    assert 'Привет, @Игрок!' in page.locator('.live-card').inner_text()
    page.locator('main>.dock button').first.click()
    section('rooms')
    switch=page.locator('form [role=switch]').first
    before=switch.is_checked()
    switch.click()
    page.wait_for_function('!document.querySelector("form[inert]")')
    assert switch.is_checked()!=before
    switch.click()
    page.wait_for_function('!document.querySelector("form[inert]")')
    assert switch.is_checked()==before
    page.locator('form input[type=number]').first.fill('-1')
    page.locator('main>.dock button.primary').click()
    page.locator('.field-error').first.wait_for()
    page.locator('main>.dock button').first.click()
    init_panel()
    page.locator('.scope').wait_for()
    shot('overview-test')
    page.locator('.scope').click()
    assert page.locator('.scope strong').inner_text()=='2'
    fits()
    section('roster')
    page.locator('.open-row').first.click()
    text('Сохранить заметку').wait_for()
    page.keyboard.press('Escape')
    section('recruit')
    page.locator('.open-row').first.click()
    text('Одобрить').wait_for()
    page.keyboard.press('Escape')
    section('rules');text('Создать правило').click()
    text('Сохранить правило').click()
    page.locator('.field-error').first.wait_for()
    page.keyboard.press('Escape')
    section('clanprofile')
    page.locator('form input').first.fill('Winter Test')
    assert 'Winter Test' in page.locator('.live-content').inner_text()
    section('builder')
    page.locator('.editor5').wait_for()
    page.goto(base+'/demo?section=rooms')
    page.evaluate("""()=>{const old=api;let offline=true;window.api=(name,data)=>{
        if(name==='save'&&offline){offline=false;return Promise.reject(Error('503'))}
        return old(name,data)
    }}""")
    before=switch.is_checked()
    switch.click()
    text('Повторить').wait_for()
    assert switch.is_checked()==before
    text('Повторить').click()
    page.wait_for_function('!document.querySelector("form[inert]")')
    assert switch.is_checked()!=before
    for w in [360,390,768,1024,1440]:
        page.set_viewport_size(dict(width=w,height=880))
        page.goto(base+'/demo?section=modules')
        page.locator('.module-grid06').wait_for()
        fits()
        if w<=850:
            page.locator('.section-menu').click()
            page.locator('aside a[data-key="intake"]').click()
            text('Настроить вопрос').click()
            fits();page.keyboard.press('Escape')
        page.locator('.finder').click();page.locator('.palette input').wait_for()
        fits();page.keyboard.press('Escape')
        init_panel()
        page.locator('.scope').wait_for()
        fits()
    assert not errors,errors
    browser.close()
    print('OK · winter, search, preview, drawers, switches, rollback, validation, HUD, 360–1440 px')
