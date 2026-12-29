"""Chromium with local assets and simulated developer data only."""
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
import shutil

root=Path(__file__).resolve().parents[1]/'bunker_ui'
records=[dict(name='Discord MT '+str(i),gid=str(200000000000000000+i),connected=True,
              online=True,status='active' if i else 'paused',plan=dict(name='Pro' if i else 'Basic',disabled=[]))
         for i in range(5)]
home=dict(headline='BUNKER',intro='Описание проекта',world='Кланы',connect='Войти',winter=True)
def serve(route):
    path=urlsplit(route.request.url).path
    if path in ('/developer','/inbox','/players'):
        return route.fulfill(path=root/'index.html')
    if path.startswith('/ui/') and not path.endswith(('.js','.css')):
        return route.fulfill(body='')
    if path.startswith('/ui/') and (root/Path(path).name).is_file():
        return route.fulfill(path=root/Path(path).name)
    if path=='/api/home-content':
        return route.fulfill(json=home)
    if path=='/api/developer':
        data=route.request.post_data_json
        if data.get('op')=='home_content':
            home.update({k:data[k] for k in home})
        if route.request.post_data_json.get('op')=='license_history':
            return route.fulfill(json=dict(items=[dict(actor='system',event='basic',ts=1700000000,
                previous={},current=dict(tier='Basic',status='active',disabled=['music']))],more=False))
        return route.fulfill(json=dict(records=records,browsers=[],audit=[],home_content=home,plan_templates={}))
    if path=='/api/player-ad':
        return route.fulfill(json=dict(name='Player',profile=None))
    if path=='/api/players':
        return route.fulfill(json=dict(now=1700000000,items=[dict(name='Test',region='EU',playstyle='Vanilla',
            profession='Билдер',hours=1000,bio='Rust',contact='example',views=0,expires=1700086400,ref='abc',revision='rev')]))
    if path=='/api/directory':
        return route.fulfill(json=dict(views=1,ok=True))
    if path=='/api/inbox':
        req=route.request.post_data_json
        ticket=dict(id=42,uid='123456789012345678',subject='Ошибка установки',category='Ошибка',
                    priority='Высокий',updated=1700000000,closed=0)
        queue=req.get('queue','')
        return route.fulfill(json=dict(developer=True,counts=dict(active=1,closed=0),queue=queue,
            tickets=[ticket] if queue=='active' else [],current=ticket if req.get('ticket')==42 else None,
            messages=[dict(body='Проверка',sender=ticket['uid'],ts=1700000000)],alerts=[]))
    route.fulfill(json=dict(items=[],copies=[],servers=[],errors=[],planned=[],history=[]))

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'))
    page=browser.new_page(service_workers='block',reduced_motion='reduce')
    page.set_default_timeout(15000)
    page.route('**/*',serve)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    for width in [390,768,1440]:
        page.set_viewport_size(dict(width=width,height=920))
        page.goto('https://bunker.test/developer')
        cards=page.locator('.server-cards a')
        cards.first.wait_for()
        assert cards.count()==5 and not page.locator('form.grant:visible').count()
        page.get_by_text('Главная страница · контент',exact=True).click()
        toggle=page.get_by_role('switch',name='Зимнее оформление для посетителей')
        before=toggle.is_checked()
        toggle.click()
        page.get_by_text('Опубликовать тексты и оформление',exact=True).click()
        page.wait_for_function("before=>document.body.classList.contains('winter')!==before",arg=before)
        assert home['winter']!=before
        cards.first.wait_for()
        page.locator('main select').first.select_option('inactive')
        assert cards.count()==1
        url=cards.first.get_attribute('href')
        page.goto('https://bunker.test'+url)
        page.locator('form.grant').wait_for()
        assert page.locator('form.grant').count()==1
        assert 'WIPE CENTER' in page.locator('form.grant').inner_text()
        page.locator('form.grant .module-checks select').first.select_option('deny')
        page.get_by_text('История лицензии и тарифа',exact=True).click()
        page.get_by_text('Бесплатная установка',exact=True).wait_for()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        page.evaluate("""() => {main.replaceChildren();plan08(main,{history:[],roster:[],assignees:[],plan:{},wipe:0},'1',()=>{})}""")
        page.locator('summary').filter(has_text='Назначить вайп').click()
        page.get_by_text('Добавить задачу или цель фарма',exact=True).click()
        assert page.locator('.wipe-tasks fieldset').count()==1
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        page.goto('https://bunker.test/inbox')
        page.get_by_text('Выберите очередь обращений.').wait_for()
        page.get_by_text('Закрытые · 0').click()
        page.get_by_text('Нет закрытых обращений.').wait_for()
        page.get_by_text('Активные · 1').click()
        page.locator('.ticket-row').click()
        page.get_by_text('Закрыть обращение').wait_for()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        page.goto('https://bunker.test/players')
        page.get_by_text('Открыть анкету',exact=True).click()
        page.get_by_text('Просмотры · 1',exact=True).wait_for()
        page.get_by_text('Пожаловаться',exact=True).click()
        page.locator('article textarea').fill('Неверные данные')
        page.get_by_text('Отправить жалобу',exact=True).click()
        page.get_by_text('Жалоба отправлена',exact=True).wait_for()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        page.evaluate("""async()=>{main.replaceChildren();await studio57(main,'history','123',{
            categories:['Музыка'],items:[{action:'play',actor:'2',level:'Ошибка',category:'Музыка',
            count:3,first:1700000000,last:1700000030,hint:'Проверьте права',cause:'Forbidden',code:'#ERR-00000001'}]})}""")
        page.get_by_text('#ERR-00000001').wait_for(timeout=3000)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        page.evaluate("""async()=>{main.replaceChildren();await studio57(main,'copies','123',{
            rev:0,version:'v',copies:[],databases:[],hours:24,keep:7,
            portable:{format:11,guild:'123',settings:{logmode:'normal'}}})}""")
        page.get_by_text('Сохранить расписание').wait_for(timeout=3000)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
    assert not errors,errors
    browser.close()
print('OK · developer list, filters, server page, tasks, tickets, player views and reports · 390/768/1440')
