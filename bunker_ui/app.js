const topics=[["review", "Набор в клан", "Анкеты новичков, проверка Steam и решения офицеров."], ["raid", "Сбор на рейд", "Тревога, отметки готовности и распределение позиций."], ["vault", "Сейф кодов", "Выдача кодов по ролям и история просмотров."], ["steam", "Подключение Steam", "Проверка профилей через Steam Web API."], ["support", "Поддержка", "Личные обращения и настройка службы поддержки."], ["mod", "Модерация", "История дел и журнал инцидентов на сервере."]]
const paths=['','M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2 M12 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M18 7v6m-3-3h6','M5 17v-6a7 7 0 0 1 14 0v6M3 17h18v4H3z M12 1v2M2 4l2 2m18-2-2 2M9 12v-2l1-1','M3 10h18v12H3zM7 10V7a5 5 0 1 1 10 0v3M12 15v2','M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M3 12h18M12 3q-8 9 0 18 8-9 0-18','M3 14v-3a9 9 0 0 1 18 0v5q0 5-9 5M3 12h4v6H3zM21 12h-4v6h4z','M12 2l9 4v6q0 6-9 10-9-4-9-10V6zM8 12l3 3 5-6']
const $=q=>document.querySelector(q),main=$('main'),route=location.pathname
function el(tag,parent,text,cls){
 const node=document.createElement(tag);node.textContent=text;node.className=cls||'';parent.append(node);return node
}
function page(label,title){
 main.className='page';main.replaceChildren();el('small',main,label,'page-eyebrow');el('h2',main,title,'page-title');document.title=title+' — BUNKER'
}
let activeGuild=null
const previewAPI=route==='/demo'?demoFlow():null
document.body.dataset.screen=route.slice(1)||'home'
async function api(action,data){
 if(previewAPI&&action!=='home-content')return previewAPI(action,data)
 if(data&&activeGuild)data={gid:activeGuild,...data}
 const limit=action==='installation'?305000:action==='toggle'||(action==='save'&&(data?.sections?.modules||data?.group==='modules'))?75000:25000
 const r=await fetch('/api/'+action,{...(data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{}),signal:AbortSignal.timeout(limit)})
 if(r.status===429&&r.headers.get('Retry-After')?.match(/^\d+$/))throw Error('Повторите через '+r.headers.get('Retry-After')+' с.')
 if(!r.ok){
   let detail=''
   try{
     const payload=await r.clone().json()
     detail=payload?.error?.message||''
   }catch{}
   if(!detail)detail=await r.text()
   const error=Error(detail||String(r.status))
   error.status=r.status
   error.code=r.headers.get('X-Bunker-Error-Code')||''
   error.requestId=r.headers.get('X-Bunker-Request-ID')||''
   if(r.status===409&&['save','toggle'].includes(action))error.conflict=true
   throw error
 }
 return r.json()
}
function trouble(e){
 if(route==='/developer'&&e.message==='403'){
 page('BUNKER','Доступ запрещён');el('p',main,'Кабинет доступен только разработчику.');return
 }
 if(['401','403'].includes(e.message)){
 page('ЛИЧНЫЙ КАБИНЕТ','Вход через Discord')
 main.classList.add('login06')
 const error=new URLSearchParams(location.search).get('error')
 if(error)el('p',main,({setup:'Вход через Discord ещё не настроен. Владельцам доступна личная ссылка.',discord:'Вход отменён или Discord не ответил.',state:'Ссылка устарела. Начните вход заново.'})[error]||'Повторите вход.')
 el('a',main,'Войти через Discord →','button primary').href='/oauth/start'
 el('h3',main,'Вход для владельца через бота')
 el('p',main,'Владелец сервера открывает /settings в Discord и нажимает «Веб-панель». Используйте последнюю ссылку в течение пяти минут. Никому её не пересылайте.')
 el('a',main,'Инструкция по входу →','button').href='/docs#panel';installLink(main)
 }else{
 page('ВЕБ-ПАНЕЛЬ',e.message==='503'?'Бот временно недоступен. Повторите вход позже.':e.message==='409'?'Настройки изменились или идёт обслуживание':'Не удалось выполнить запрос')
 el('button',main,'Обновить').onclick=()=>location.reload()
 }
}
async function panel(){
 const token=location.hash.slice(1);history.replaceState(null,'','/panel'+location.search);page('ВЕБ-ПАНЕЛЬ','Проверка доступа…');Desk.skeleton(main)
 if(token){await api('login',{token});await syncHeader()}
 dashboard(await api('state'))
}
const navToggle=$('.nav-toggle'),siteLinks=$('.site-links')
if(navToggle&&siteLinks){
 navToggle.onclick=()=>{
   const open=navToggle.getAttribute('aria-expanded')!=='true'
   navToggle.setAttribute('aria-expanded',String(open));siteLinks.classList.toggle('is-open',open)
 }
 const extra=$('#extra-links'),more=$('.more-nav'),trigger=more.querySelector('button')
 function expanded(open){
   extra.hidden=!open
   trigger.setAttribute('aria-expanded',String(open))
 }
 trigger.onclick=()=>expanded(extra.hidden)
 more.addEventListener('focusout',e=>{if(!more.contains(e.relatedTarget))expanded(false)})
 document.addEventListener('DOMContentLoaded',()=>{
   for(const a of extra.querySelectorAll('a'))a.insertAdjacentHTML('afterbegin',symbol(a.dataset.icon))
 })
 function closeNavigation(){
   expanded(false)
   navToggle.setAttribute('aria-expanded','false')
   siteLinks.classList.remove('is-open')
 }
 document.addEventListener('keydown',e=>{
   if(e.key!=='Escape')return
   if(!extra.hidden){expanded(false);trigger.focus()}
   else if(siteLinks.classList.contains('is-open')){closeNavigation();navToggle.focus()}
 })
 siteLinks.addEventListener('click',e=>{if(e.target.closest('a'))closeNavigation()})
 document.addEventListener('click',e=>{
   if(!more.contains(e.target))expanded(false)
   if(!navToggle.contains(e.target)&&!siteLinks.contains(e.target))closeNavigation()
 })
 function currentLink(){
   const current=route==='/'&&location.hash==='#plans'?'/#plans':route
   for(const a of siteLinks.querySelectorAll('a')){
     if(a.getAttribute('href')===current)a.setAttribute('aria-current','page')
     else a.removeAttribute('aria-current')
   }
   more.classList.toggle('selected',!!extra.querySelector('[aria-current]'))
 }
 currentLink()
 window.addEventListener('hashchange',currentLink)
}
const siteContent=api('home-content').catch(()=>({}))
syncHeader()
if(location.hostname==='127.0.0.1' && route!=='/demo'){
 const badge=el('span',document.querySelector('.brand'),' • проверка…')
 async function checkLocalBot(){
   try{
     const status=await api('status')
     badge.textContent=status.online?' • в сети':' • нет связи'
   }catch{badge.textContent=' • сайт недоступен'}
 }
 checkLocalBot()
 setInterval(checkLocalBot,15000)
}
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
window.addEventListener('focus',()=>syncHeader(true))
if(['/team','/ideas','/clan'].includes(route))page('BUNKER','Загрузка…')
else if(route==='/inbox')inbox().catch(trouble)
else if(route==='/about')about()
else if(route==='/developer')developer().catch(trouble)
else if(route==='/account')preferences().catch(trouble)
else if(route==='/docs')docs()
else if(route==='/servers')servers().catch(trouble)
else if(route==='/status')statusView()
else if(route==='/updates')updates()
else if(route==='/clan-profile')clanProfilePage().catch(trouble)
else if(route==='/clan-top')clanTopPage().catch(trouble)
else if(route==='/players')playerDirectory().catch(trouble)
else if(route==='/rust-tools')rustTools()
else if(route==='/spectator')spectatorPage()
else if(route==='/clan-apply')clanApplyPage().catch(trouble)
else if(route==='/apply-bot')applyBotPage().catch(trouble)
else if(route==='/demo'){
 tab='modules'
 window.addEventListener('DOMContentLoaded',()=>api('state').then(dashboard).catch(trouble),{once:true})
}
else if(route==='/panel')panel().catch(async e=>{
 if(e.message==='401'&&!location.search){try{await servers();return}catch{}}
 trouble(e)
})
else{
 refreshStatus();setInterval(()=>{if(!document.hidden)refreshStatus()},30000);topics.forEach(([id,title,desc],i)=>{
 const a=el('a',$('.feature-grid'),'','card feature-card');a.href='/docs#'+id
 el('span',a,'→');const image=el('img',a,'','brand-module-icon');image.src='/ui/bnkr_'+['application','raid','vault','profile','support','shield'][i]+'.png';image.width=64;image.height=64;image.alt='';image.loading='lazy'
 el('h3',a,title);el('p',a,desc)
 })
 loadHomeNews()
 siteContent.then(d=>{for(const [k,s] of Object.entries({headline:'.citadel-copy h2',intro:'.citadel-copy p',world:'.immersive-scene .scene-copy p:not(.eyebrow)',connect:'.clan-cta-content p:not(.eyebrow)'})){if(typeof d[k]==='string'&&$(s))$(s).textContent=d[k]}}).catch(()=>{})
}

async function loadHomeNews(){
 const list=$('#home-news')
 if(!list)return
 list.replaceChildren();Desk.skeleton(list)
 try{
   const rows=await api('updates')
   list.replaceChildren()
   for(const entry of rows.slice(0,3)){
     const a=el('a',list,'','news-card');a.href='/updates'
     if(entry.date)el('small',a,new Date(entry.date).toLocaleDateString('ru-RU',{year:'numeric',month:'long',day:'numeric',timeZone:'Europe/Moscow'}))
     el('h3',a,entry.title)
     const description=[...(entry.new||[]),...(entry.changed||[]),...(entry.fixed||[])][0]
     if(description)el('p',a,description)
     el('span',a,'Читать →','news-more')
   }
   if(!rows.length)el('p',list,'Обновлений пока нет.')
 }catch{list.replaceChildren();el('a',list,'Открыть журнал обновлений →','text-link').href='/updates'}
}

async function refreshStatus(){
 const node=$('#status')
 if(!node)return
 try{
 const {online,servers}=await api('status')
 node.textContent=online===true?'В сети':online===false?'Нет соединения':'Нет данных'
 node.className=online?'live':''
 $('#servers').textContent=servers??'—'
 }catch{node.textContent='Нет данных';node.className='';$('#servers').textContent='—'}
}

// === Заявка на бота: единая форма для всех точек входа ===
async function applyBotPage(){
 page('BUNKER / ПОДКЛЮЧЕНИЕ','Подключить BUNKER')
 el('p',main,'Установите BASIC в Discord и запустите /setup. Для PRO сообщите ID сервера в поддержке.')
 accessLinks(main)
}
function inviteHref(value){
 const v=String(value||'').trim()
 return /^(?:https?:\/\/)?(?:discord\.gg|discord\.com\/invite)\/[a-z0-9-]+\/?$/i.test(v)?(/^https?:\/\//i.test(v)?v:'https://'+v):null
}
function clanCard(parent,c,detail=false){
 const card=el('article',parent,'','clan-card')
 if(c.banner_url&&/^https:\/\/cdn\.discordapp\.com\//i.test(c.banner_url)){const img=el('img',card);img.className='clan-banner';img.src=c.banner_url;img.alt='';img.loading='lazy'}
 const heading=el('div',card,'','clan-title')
 if(c.logo_url&&/^https:\/\/cdn\.discordapp\.com\//i.test(c.logo_url)){const img=el('img',heading);img.className='clan-logo';img.src=c.logo_url;img.alt='';img.loading='lazy';img.width=48;img.height=48}
 const tag=String(c.tag||'').replace(/^\[|\]$/g,'')
 el('h3',heading,(tag?'['+tag+'] ':'')+c.name)
 el('span',heading,c.recruiting?'🟢 НАБОР ОТКРЫТ':'🔴 НАБОР ЗАКРЫТ',c.recruiting?'recruit-badge open':'recruit-badge closed')
 el('p',card,c.description||'Описание не заполнено.')
 if(c.region||c.server_type)el('small',card,[c.region,c.server_type].filter(Boolean).join(' · '))
 if(c.achievements)el('p',card,'Достижения: '+c.achievements)
 if(!c.available)el('small',card,'Сервер временно недоступен для подключения.')
 if(c.min_age!=null||c.min_hours!=null)el('p',card,[c.min_age!=null?'Возраст: '+c.min_age+'+':null,c.min_hours!=null?'Rust: от '+c.min_hours+' ч':null].filter(Boolean).join(' · '))
 if(c.panel_note)el('p',card,'Условия Discord: '+c.panel_note)
 const stats=el('div',card,'','clan-telemetry')
 for(const [label,value] of [
   ['Голосовая активность (ч)',Number(c.voice_hours||0).toFixed(1)],
   ['Онлайн',c.online_count??'—'],['В голосе',c.voice_online??c.avg_online??0],['Размер состава',c.member_count??0]
 ]){
   const cell=el('div',stats);el('small',cell,label);el('strong',cell,value)
 }
 const roles=el('div',card,'','clan-roster')
 for(const name of ['Лидер','Офицеры','Рейд-лидеры','Основа','Рекруты','Без роли']){
   const cell=el('div',roles);el('small',cell,name);el('b',cell,c.roster_summary?.[name]??'—')
 }
 if(c.online_count==null)el('small',card,'Онлайн по статусам Discord недоступен.')
 if(c.telemetry_at)el('small',card,'Телеметрия · '+new Date(c.telemetry_at*1000).toLocaleString('ru-RU'))
 if(c.specialization)el('p',card,'Специализация: '+c.specialization)
 if(c.requirements)el('p',card,'Требования: '+c.requirements)
 if(c.wipe_schedule)el('p',card,'Вайпы: '+c.wipe_schedule)
 if(detail&&c.contact_discord)el('p',card,'Контакт: '+c.contact_discord)
 if(detail&&c.social_links)el('p',card,'Соцсети: '+c.social_links)
 const actions=el('div',card,'','actions')
 const star=el('button',actions,'','imm-favorite');star.type='button'
 const updateStar=()=>{const on=clanFavorites().includes(c.gid);star.textContent=on?'★ В избранном':'☆ В избранное';star.setAttribute('aria-pressed',String(on))}
 updateStar();star.onclick=()=>{const old=clanFavorites();try{localStorage.setItem('bunker-clans',JSON.stringify(old.includes(c.gid)?old.filter(x=>x!==c.gid):[...old,c.gid].slice(-100)))}catch{}updateStar()}
 if(!detail)el('a',actions,'Карточка клана','button').href='/clan-profile?gid='+encodeURIComponent(c.gid)
 const invite=inviteHref(c.invite_link)
 if(invite){const a=el('a',actions,'Discord','button');a.href=invite;a.target='_blank';a.rel='noopener noreferrer'}
 if(c.recruiting&&c.available)el('a',actions,'Подать заявку в клан','button primary').href='/clan-apply?gid='+encodeURIComponent(c.gid)
 else if(c.recruiting&&!c.available)el('small',actions,'Приём заявок временно недоступен.')
 return card
}
function clanFavorites(){try{const v=JSON.parse(localStorage.getItem('bunker-clans')||'[]');return Array.isArray(v)?v.filter(x=>typeof x==='string'&&/^\d{15,20}$/.test(x)).slice(0,100):[]}catch{return []}}
async function clanTopPage(){
 page('BUNKER / КАТАЛОГ','Кланы и серверы')
 el('p',main,'Живой каталог кланов BUNKER. Найдите подходящий состав, сравните активность и подайте заявку при открытом наборе.')
 const mine=el('a',main,'Управление моим кланом','button');mine.href='/servers'
 const controls=el('div',main,'','clan-filters card')
 const search=el('input',el('label',controls,'Название или тег'));search.type='search';search.maxLength=100;search.placeholder='Найти клан…'
 const open=el('input',el('label',controls,'Только открытый набор','check'));open.type='checkbox'
 const sort=el('select',el('label',controls,'Сортировка'))
 for(const [value,title] of [['voice','Голосовая активность'],['online','Онлайн'],['members','Размер состава'],['name','Название А–Я'],['recent','Недавно обновлённые']])sort.add(new Option(title,value))
 const extra={}
 for(const [k,title,values] of [['region','Регион',['','EU','RU/CIS','NA','SA','ASIA','OCE','OTHER']],['server_type','Тип сервера',['','Vanilla','x2','x3','x5+','Modded','Other']]]){const f=el('select',el('label',controls,title));for(const v of values)f.add(new Option(v||'Все',v));extra[k]=f}
 for(const [k,title,max] of [['age','Ваш возраст',120],['hours','Ваши часы Rust',1000000],['online','В голосе от',1000000]]){const f=el('input',el('label',controls,title));f.type='number';f.min=0;f.max=max;f.step=1;f.placeholder='Любое';extra[k]=f}
 const favorite=el('input',el('label',controls,'Избранное на этом устройстве','check'));favorite.type='checkbox'
 const reset=networkButton(controls,'Сбросить фильтры',async()=>{
   search.value='';open.checked=favorite.checked=false;sort.value='voice'
   for(const f of Object.values(extra))f.value=''
   offset=0;clearTimeout(timer);await draw()
 })
 const list=el('div',main,'','clan-grid'),status=el('p',main,'','state06');status.setAttribute('role','status')
 const pagination=el('div',main,'','actions'),prev=el('button',pagination,'← Назад'),next=el('button',pagination,'Далее →')
 prev.disabled=next.disabled=true
 let generation=0,timer,offset=0
 const size=20
 async function draw(){
   const current=++generation
   status.textContent='Загрузка…'
   try{
     const filters=Object.fromEntries(Object.entries(extra).map(([k,f])=>[k,f.value]));if(favorite.checked)filters.favorites=clanFavorites()
     const rows=await api('clan-top',{limit:size+1,offset,search:search.value.trim(),recruiting:open.checked,sort:sort.value,filters})
     if(current!==generation)return
     const clans=rows.slice(0,size);prev.disabled=offset===0;next.disabled=rows.length<=size
     list.replaceChildren();for(const c of clans)clanCard(list,c)
     const filtered=Boolean(search.value.trim()||open.checked||favorite.checked||Object.values(extra).some(f=>f.value))
     status.textContent=clans.length?'Показаны '+(offset+1)+'–'+(offset+clans.length):filtered?'По выбранным фильтрам кланов нет.':'Публичных карточек пока нет. Владелец может опубликовать карточку в панели управления.'
   }catch(e){if(current===generation){status.textContent='Не удалось загрузить каталог. ';networkButton(status,'Повторить',draw)}}
 }
 search.oninput=()=>{generation++;offset=0;clearTimeout(timer);timer=setTimeout(draw,250)}
 open.onchange=sort.onchange=()=>{offset=0;clearTimeout(timer);draw()}
 for(const f of [...Object.values(extra),favorite])f.onchange=()=>{if(f.reportValidity()){offset=0;draw()}}
 prev.onclick=()=>{offset=Math.max(0,offset-size);draw()};next.onclick=()=>{offset+=size;draw()}
 await draw()
 const update=setInterval(()=>{if(document.visibilityState==='visible'&&!document.activeElement?.closest('.clan-filters,.clan-grid,.actions'))draw()},30000)
 window.addEventListener('pagehide',()=>clearInterval(update),{once:true})
}
async function clanProfilePage(){
 const gid=new URLSearchParams(location.search).get('gid')
 if(!gid||!/^[0-9]{15,20}$/.test(gid)){page('ПРОФИЛЬ КЛАНА','Клан не найден');return}
 const c=await api('clan-profile',{op:'get',gid})
 if(!c.gid){page('ПРОФИЛЬ КЛАНА','Клан не найден');return}
 page('BUNKER / КЛАН',c.name);el('a',main,'← Топ кланов','button').href='/clan-top'
 const container=el('div',main,'','clan-detail');clanCard(container,c,true)
 if(c.report_revision)reportPublication(main,{kind:'clan',target:gid,revision:c.report_revision})
 const timer=setInterval(async()=>{try{const next=await api('clan-profile',{op:'get',gid});if(next.gid){container.replaceChildren();clanCard(container,next,true)}}catch(e){if(e.message==='403'){clearInterval(timer);container.replaceChildren();el('p',container,'Карточка больше не опубликована.')}}},30000)
 window.addEventListener('pagehide',()=>clearInterval(timer),{once:true})
}
async function clanApplyPage(){
 const gid=new URLSearchParams(location.search).get('gid')
 if(!gid||!/^[0-9]{15,20}$/.test(gid)){page('ЗАЯВКА В КЛАН','Клан не найден');return}
 const c=await api('clan-profile',{op:'get',gid})
 if(!c.gid){page('ЗАЯВКА В КЛАН','Клан не найден');return}
 page('ЗАЯВКА В КЛАН',c.name)
 el('p',main,c.description||'')
 if(c.requirements)el('p',main,'Требования: '+c.requirements)
 if(!c.recruiting||!c.available){el('p',main,'Приём заявок закрыт или временно недоступен.');return}
 const me=await api('me')
 if(!me.oauth){el('a',main,'Войти через Discord','button primary').href='/oauth/start';return}
 const data=await api('clan-apply',{op:'form',clan_gid:gid})
 const form=el('form',main,'','card application-form')
 el('h3',form,'Анкета кандидата')
 if(data.already_member||data.pending||data.cooldown_until*1000>Date.now()){
   el('strong',form,data.already_member?'Вы уже в составе клана':data.pending?'Ваша заявка уже на рассмотрении':'Повторная подача пока недоступна')
   el('p',form,data.already_member?'Новая анкета не требуется.':data.pending?'Дождитесь решения штаба.':'Вы сможете отправить новую анкету '+new Date(data.cooldown_until*1000).toLocaleString('ru')+'.')
   el('a',form,'Карточка клана','button').href='/clan-profile?gid='+gid
   return
 }
 const criteria=el('div',form,'','application-criteria')
 for(const rule of [data.enforce_age?'Возраст '+data.min_age+'+':'Возраст указывается в анкете','От '+data.min_hours+' ч Rust',data.blockvac?'Steam без VAC и игровых банов':'Часы или Steam',data.cooldown?'Кулдаун после отказа: '+data.cooldown+' ч':null].filter(Boolean))el('span',criteria,rule)
 const grid=el('div',form,'','setting-grid')
 const nick=inputField(grid,'Игровой ник','text',80,true);nick.autocomplete='nickname'
 const age=inputField(grid,'Возраст','number',3,true);Object.assign(age,{min:Math.max(13,data.enforce_age?data.min_age:13),max:99,step:1})
 const steam=inputField(form,data.blockvac?'Ссылка на Steam / SteamID64':'Часы в Rust или ссылка на Steam','text',200,true)
 steam.placeholder=data.blockvac?'https://steamcommunity.com/id/…':'1200 или https://steamcommunity.com/id/…'
 el('small',form,data.blockvac?'Проверим часы и блокировки Steam.':'При вводе числа часы проверит штаб; ссылка позволяет проверить их через Steam API.')
 const answers=data.questions.map(q=>{
   const f=inputField(form,q.title+(q.required?' *':''),q.kind==='long'?'textarea':q.kind==='url'?'url':'text',500,q.required)
   if(q.kind==='number'){f.inputMode='numeric';f.pattern='[0-9]+'}
   return f
 })
 const send=el('button',form,'Отправить заявку','primary'),status=el('p',form)
 form.onsubmit=async e=>{
   e.preventDefault();if(send.disabled||!Desk.valid(form))return
   send.disabled=true
   status.textContent=''
   try{const receipt=await api('clan-apply',{op:'submit',clan_gid:gid,revision:data.revision,nick:nick.value.trim(),age:Number(age.value),steam_or_hours:steam.value.trim(),answers:answers.map(f=>f.value.trim())});page('ЗАЯВКА В КЛАН','Заявка отправлена');el('p',main,'Заявка №'+receipt.id+' передана штабу клана.');el('a',main,'Топ кланов','button').href='/clan-top'}
   catch(e){status.textContent=Desk.message(e);status.setAttribute('role','alert')}
   finally{send.disabled=false}
 }
}
