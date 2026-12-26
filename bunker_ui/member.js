const bunkerInstall=document.getElementById('basic-link').href
const bunkerSupport=document.getElementById('pro-link').href
function accessLinks(parent){
 el('a',parent,'Установить бесплатно','button primary').href=bunkerInstall
 el('a',parent,'Получить PRO','button').href=bunkerSupport
}
let identity=null,headerRun=0
function face(parent,name,url){
 const node=el('div',parent,Array.from(name||'?')[0].toUpperCase(),'avatar')
 if(url){
 const img=el('img',node);img.alt='';img.onerror=()=>img.remove();img.src=url
 }
 return node
}
function toast(text){
 const t=el('div',document.body,text,'toast');t.setAttribute('role','status')
 setTimeout(()=>t.remove(),3800)
}
async function syncHeader(check=false){
 if(location.hostname==='127.0.0.1' && route==='/demo'){
   document.querySelector('.site-links')?.remove()
   document.querySelector('.nav-toggle')?.remove()
   document.querySelector('#member').textContent='Демо · без Discord'
   return
 }
 const run=++headerRun
 let me
 try{me=await api('me')}catch{return}
 if(run!==headerRun)return
 if(check&&identity&&identity.uid!==me.uid&&['/panel','/servers','/account','/developer'].includes(route)){location.reload();return}
 identity=me
 if(me.contact)for(const link of document.querySelectorAll('a[href="/contact"]'))link.href='https://discord.com/users/'+me.contact
 const node=$('#member');node.replaceChildren()
 document.querySelectorAll('.notice').forEach(n=>n.remove())
 if(me.notice||me.maintenance){
 const bar=el('div',document.body,[me.maintenance?'Идёт обслуживание бота':null,me.notice].filter(Boolean).join(' · '),'notice')
 $('header').after(bar)
 }
 if(!me.uid){el('a',node,'Войти →','button').href='/panel';return}
 const details=el('details',node),summary=el('summary',details)
 face(summary,me.name,me.avatar?'https://cdn.discordapp.com/avatars/'+me.uid+'/'+me.avatar+'.png?size=64':'')
 el('b',summary,me.name);el('span',summary,'⌄')
 const menu=el('div',details,'','dropdown')
 if(me.oauth){
 el('a',menu,'Уведомления и поддержка').href='/inbox'
 el('a',menu,'Мои серверы').href='/servers'
 el('a',menu,'Мой профиль').href='/servers#profile'
 }else el('a',menu,'Управление').href='/panel'
 el('a',menu,'Настройки аккаунта').href='/account'
 if(me.developer)el('a',menu,'Панель разработчика').href='/developer'
el('a',menu,'Топ кланов').href='/clan-top'
 accessLinks(menu)
 logout(menu)
 if(new URLSearchParams(location.search).has('welcome')){
 toast('Вы вошли как '+me.name);history.replaceState(null,'',route)
 }
}
document.addEventListener('click',e=>{const d=document.querySelector('#member details');if(d&&!d.contains(e.target))d.open=false})
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelector('#member details')?.removeAttribute('open')})
function about(){
 page('BUNKER  /  RUST','О проекте')
 el('p',main,'BUNKER помогает кланам Rust принимать новичков, планировать рейды и управлять сервером Discord.')
 const card=el('article',main);card.id='contact'
 el('small',card,'РАЗРАБОТЧИК');el('h3',card,'1lement')
 el('p',card,'BASIC доступен сразу. Для подключения PRO укажите ID сервера в поддержке.')
 el('button',card,'Скопировать ник').onclick=async()=>{try{await navigator.clipboard.writeText('1lement');toast('Ник скопирован')}catch{toast('Ник в Discord · 1lement')}}
 api('me').then(m=>{if(m.contact)el('a',card,'Профиль Discord →','button primary').href='/contact'})
 accessLinks(card)
}
async function preferences(){
 const m=await api('me');if(!m.uid)throw Error('401')
 page('АККАУНТ',m.name)
 el('p',main,m.oauth?'Вход через Discord · до 7 дней':'Вход по личной ссылке · 30 минут')
 el('a',main,'Обновить список через Discord','button').href='/oauth/start'
 el('button',main,'Выйти на всех устройствах').onclick=async()=>{if(confirm('Завершить все сеансы?')){await api('revoke',{});location.replace('/')}}
}
const names={none:'Доступен BASIC',active:'Одобрено',pending:'На рассмотрении',rejected:'Отклонено',paused:'Приостановлено',expired:'Срок истёк'}
function inputField(parent,label,kind='text',limit=100,required=true){
 const box=el('label',parent,label),f=el(kind==='textarea'?'textarea':'input',box)
 if(kind!=='textarea')f.type=kind
 f.required=required;f.maxLength=limit
 return f
}
async function servers(){
 const profileOnly=location.hash==='#profile'
 page('DISCORD',profileOnly?'Мой профиль':'Мои серверы')
 const loading=el('div',main,'','skeleton')
 const data=await api('servers',{});loading.remove()
 if(profileOnly)el('p',main,'Выберите сервер для просмотра наград и уведомлений.')
 if(data.developer)el('p',main,'Discord · '+(data.developer.latency??'—')+' мс / Панель работает '+data.developer.uptime+' мин')
 const search=el('input',main);search.placeholder='Поиск по названию или ID';search.type='search'
 const list=el('div',main)
 const storageKey='stars-'+(await api('me')).uid
 let stars=[]
 try{stars=JSON.parse(localStorage.getItem(storageKey)||'[]')}catch{}
 function draw(){
 list.replaceChildren()
 for(const installed of [true,false]){
 if(!installed&&profileOnly)continue
 const guilds=data.guilds.filter(g=>g.installed===installed&&(g.name+' '+g.id).toLowerCase().includes(search.value.trim().toLowerCase())).sort((a,b)=>Number(stars.includes(b.id))-Number(stars.includes(a.id))||a.name.localeCompare(b.name,'ru'))
 if(!guilds.length)continue
 el('h3',list,(installed?'Подключённые серверы':'Другие серверы')+' · '+guilds.length)
 const grid=el('div',list,'','grid')
 for(const g of guilds){
 const card=el('section',grid,'','card guild'),cover=el('div',card,'','cover')
 if(g.banner)el('img',cover).src='https://cdn.discordapp.com/banners/'+g.id+'/'+g.banner+'.png?size=512'
 const star=el('button',cover,stars.includes(g.id)?'★':'☆','star');star.title='Избранное';star.setAttribute('aria-label','Избранное · '+g.name)
 star.onclick=()=>{stars=stars.includes(g.id)?stars.filter(id=>id!==g.id):[g.id,...stars];try{localStorage.setItem(storageKey,JSON.stringify(stars))}catch{}draw()}
 face(card,g.name,g.icon?'https://cdn.discordapp.com/icons/'+g.id+'/'+g.icon+'.png?size=128':'')
 el('small',card,g.ready?'В сети':g.installed&&g.status==='active'?'Загрузка или обслуживание':names[g.status],g.ready?'live':'')
 el('h3',card,g.name)
 if(g.status==='active')el('p',card,'BUNKER '+(g.plan||'Basic'))
 if(g.manage&&g.status==='active'&&g.plan==='Basic')el('a',card,'Получить PRO','button').href=bunkerSupport
 el('p',card,(g.owner?'Владелец':g.technical?'Тех. администратор':g.manage?'Управление сервером':'Участник')+(g.count!=null?' · '+g.count+' уч.':''))
 if(g.expires)el('p',card,'Срок до '+new Date(g.expires*1000).toLocaleDateString('ru'))
 if(g.reason)el('p',card,g.reason)
 if(g.ready){
 if(g.team&&!g.owner&&!g.technical)el('a',card,'Штаб','button primary').href='/team?g='+g.id
 if((g.owner||g.technical)&&!profileOnly)el('button',card,'Управлять','primary').onclick=()=>api('choose',{gid:g.id}).then(()=>location.assign('/panel')).catch(trouble)
 el('button',card,'Мой профиль').onclick=()=>profile(g.id).catch(trouble)
 }else{
 if(g.manage&&g.install_url){const a=el('a',card,'Подключить BUNKER','button primary');a.href=g.install_url;a.target='_blank';a.rel='noopener noreferrer'}
 if(g.manage&&g.status==='none')accessLinks(card)
 el('a',card,'Связаться с 1lement','button').href='/contact'
 }
 }
 }
 if(!list.children.length)el('p',list,'Подходящих серверов нет.')
 }
 search.oninput=draw;draw()
}
window.addEventListener('hashchange',()=>{if(route==='/servers')servers().catch(trouble)})
async function developer(data){
 const d=data||await api('developer',{})
 page('1LEMENT  /  BUNKER','Панель разработчика')
 developerStats(main,d)
 async function save(values,button){
 if(button)button.disabled=true
 try{const result=await api('developer',values);await developer(result);toast(result.delivery_ok===false?'Доступ сохранён. ЛС не доставлено — ссылка доступна на сайте.':result.delivery_ok===true?'Ссылка отправлена в Discord':'Сохранено')}catch(e){toast(e.message)}
 finally{if(button)button.disabled=false}
 }
 const m=d.metrics
 if(m)el('p',main,'RAM процесса · '+(m.current_ram??'—')+' МБ / Пик · '+(m.ram??'—')+' МБ / Нагрузка за 1 мин · '+(m.load??'—')+' / БД доступа · '+(m.access_size??'—')+' МБ / Все базы · '+m.size+' МБ / Свободно · '+m.free+' ГБ')
 const sections=el('div',main,'','admin')
 function block(name,open=false){
 const details=el('details',sections);details.open=open;el('summary',details,name)
 return details
 }
 const operations=block('Диагностика и копии')
 systemHealth(el('section',operations,'','card')).catch(e=>toast(e.message))
 const ads=block('Модерация анкет игроков');playerModeration(ads).catch(e=>toast(e.message))
 ops57(operations).catch(e=>toast(e.message))
 el('a',operations,'Поддержка →','button').href='/inbox'
 el('a',operations,'Модерация идей →','button').href='/ideas'
 const requests=block('Заявки и доступ',true)
 const test=el('button',requests,'Проверить ЛС разработчика');test.type='button'
 test.onclick=async()=>{test.disabled=true;try{await api('developer',{op:'test_dm'});toast('Тестовое сообщение отправлено в Discord')}catch(e){toast(e.message)}finally{test.disabled=false}}
 function grant(item){
 const form=el('form',requests,'','grant')
 if(item){
 el('small',form,names[item.status]+(item.expires?' · '+new Date(item.expires*1000).toLocaleString('ru'):''))
 el('h3',form,item.name);el('p',form,'ID · '+item.gid+(item.applicant?' / Автор · '+item.applicant:''))
 if(item.details)el('p',form,item.details)
 if(item.install){
   const link=item.install.install_url
   if(link){const a=el('a',form,'Ссылка на подключение','button');a.href=link;a.target='_blank';a.rel='noopener noreferrer';const copy=el('button',form,'Копировать ссылку');copy.type='button';copy.onclick=()=>navigator.clipboard.writeText(link).then(()=>toast('Ссылка скопирована')).catch(()=>toast('Откройте ссылку и скопируйте адрес.'))}
   el('p',form,item.install.install_sent?'Ссылка отправлена в ЛС':item.install.install_error?'ЛС не доставлено · '+item.install.install_error:'Ссылка доступна заявителю на сайте')
   const send=el('button',form,'Отправить ссылку заявителю в ЛС');send.type='button';send.onclick=()=>save({op:'send_install',gid:item.gid},send)
 }
 if(item.dm_delivery){
   const dm=item.dm_delivery
   el('p',form,'Запрошен BUNKER '+(dm.requested_plan||'Basic')+' · запрос не подтверждает оплату')
   el('p',form,dm.dm_message_id?'ЛС доставлено · '+dm.dm_message_id:'ЛС ожидает доставки · попыток '+dm.dm_attempts+(dm.dm_error?' · '+dm.dm_error:''))
   if(!dm.dm_message_id){const retry=el('button',form,'Повторить отправку в ЛС');retry.type='button';retry.onclick=()=>save({op:'retry_dm',gid:item.gid},retry)}
 }
 }
 const gid=item?null:inputField(form,'Выдать доступ вручную · Discord ID','text',20)
 const plan=el('select',el('label',form,'Тариф · Basic бесплатный, Pro платный (ручная активация)'))
 for(const n of ['Basic','Pro'])plan.add(new Option('BUNKER '+n,n))
 plan.value=item?.plan?.name||'Basic'
 const disabled=el('div',form,'','module-checks')
 el('small',disabled,'Отключить модули')
 const modules={}
 const moduleLabels={music:'Музыка',core:'CORE',cups:'Турниры',events:'События',tickets:'Тикеты',guests:'Гости',voice:'Голос',welcome:'Приветствие',heal9:'Восстановление структуры',automation:'Автоматизации'}
 for(const [key,label] of Object.entries(moduleLabels)){
   const box=el('input',el('label',disabled,label,'check'));box.type='checkbox';box.checked=item?.plan?.disabled?.includes(key)||false;modules[key]=box
 }
 const requiredModules=tier=>d.plan_templates?.[tier]||[]
 function refreshModules(){
   for(const [key,box] of Object.entries(modules))box.checked=requiredModules(plan.value).includes(key)
 }
 plan.onchange=refreshModules;if(!item)refreshModules()
 const blocked=()=>Object.keys(modules).filter(key=>modules[key].checked)
 const proDays=inputField(form,'Продлить Pro на дней · пусто: оставить срок, 0: бессрочно','number',20,false);proDays.min=0;proDays.max=3650;proDays.step=1
 const proInfo=el('p',form,item?.plan?.pro_expired?'Срок Pro закончился. Сейчас действует Basic.':item?.plan?.pro_until?'Pro до '+new Date(item.plan.pro_until*1000).toLocaleString('ru'):'Срок Pro можно задать отдельно от общего доступа.')
 function proOptions(){return plan.value==='Pro'&&proDays.value!==''?{pro_days:proDays.valueAsNumber}:{}}
 function validPro(){return plan.value!=='Pro'||proDays.reportValidity()}
 const syncPro=()=>{proDays.parentElement.hidden=plan.value!=='Pro';proInfo.hidden=plan.value!=='Pro'&&!item?.plan?.pro_expired}
 plan.onchange=()=>{refreshModules();syncPro()};syncPro()
 if(item){const p=el('button',form,'Сохранить тариф и модули');p.type='button';p.onclick=()=>{if(!validPro())return;if(plan.value==='Pro'&&item.plan?.name!=='Pro'&&!confirm('Подтвердите ручную активацию Pro.'))return;save({op:'plan',gid:item.gid,updated:item.updated,plan:plan.value,disabled:blocked(),override:true,...proOptions()},p)}}
 if(item?.delivered)el('p',form,'Последний доставленный выпуск · '+item.delivered)
 const days=inputField(form,'Общий срок доступа BUNKER · дней (0 = бессрочно)','number');days.min=0;days.max=3650;days.step=1;days.value=0
 const reason=inputField(form,'Причина решения для пользователя','text',200,false);reason.value=item?.reason||''
 const sendOnApprove=item?.status==='pending'?el('input',el('label',form,'После одобрения отправить ссылку заявителю в ЛС','check')):null
 if(sendOnApprove){sendOnApprove.type='checkbox';sendOnApprove.checked=true}
 const row=el('div',form,'','actions')
 function decision(status,title,preset){
 const btn=el('button',row,title,status==='active'?'primary':'');btn.type='button'
 btn.onclick=()=>{
 const id=item?.gid||gid.value.trim()
 const duration=preset??days.valueAsNumber
 if(!/^[0-9]{15,20}$/.test(id)){toast('Введите числовой ID сервера.');gid?.focus();return}
 if(status==='active'&&(!Number.isInteger(duration)||duration<0||duration>3650)){days.reportValidity();return}
 if(status!=='active'&&!confirm(title+' · '+id+'?'))return
 if(status==='active'&&(!validPro()||plan.value==='Pro'&&!confirm('Подтвердите ручную выдачу платного Pro.')))return
 save({op:status==='active'&&sendOnApprove?.checked?'approve_send':'decide',gid:id,status,plan:plan.value,disabled:blocked(),override:true,days:status==='active'?duration:0,reason:reason.value,updated:item?.updated,...proOptions()},btn)
 }
 }
 for(const [n,title] of [[30,'1 мес'],[60,'2 мес'],[90,'3 мес'],[180,'6 мес'],[365,'1 год'],[0,'Навсегда']])decision('active',title,n)
 decision('active','Свой срок',null)
 if(item){if(item.status!=='pending')decision('paused','Пауза',0);decision('rejected',item.status==='pending'?'Отклонить и удалить заявку':'Отозвать доступ',0)}
 form.onsubmit=e=>e.preventDefault()
 }
 const filter=inputField(requests,'Поиск по серверу / ID','text',100,false)
 const statusFilter=el('select',el('label',requests,'Статус доступа'));for(const [v,t] of [['','Все'],['pending','Ожидают'],['active','Активные'],['expired','Истекли'],['paused','Пауза'],['none','Без доступа'],['rejected','Отозванные лицензии']])statusFilter.add(new Option(t,v))
 const before=requests.children.length
 d.records.sort((a,b)=>Number(b.status==='pending')-Number(a.status==='pending')).forEach(grant)
 const forms=Array.from(requests.children).slice(before)
 function filterRecords(){const q=filter.value.trim().toLowerCase();d.records.forEach((item,i)=>{forms[i].hidden=!( (!statusFilter.value||item.status===statusFilter.value)&&(item.name+' '+item.gid).toLowerCase().includes(q))})}
 filter.oninput=statusFilter.onchange=filterRecords
 const clans=block('Каталог кланов · управление')
 const clanQuery=inputField(clans,'Поиск по названию, тегу или ID','search',100,false)
 const clanVisibility=el('select',el('label',clans,'Публичность'));for(const [v,t] of [['all','Все'],['public','Публичные'],['private','Скрытые']])clanVisibility.add(new Option(t,v))
 const clanLoad=el('button',clans,'Обновить серверы и карточки');clanLoad.type='button';const clanList=el('div',clans)
 let clanRows=[]
 function drawClans(){clanList.replaceChildren();const q=clanQuery.value.trim().toLowerCase();const found=clanRows.filter(c=>(c.name+' '+(c.tag||'')+' '+c.gid).toLowerCase().includes(q)&&(clanVisibility.value==='all'||Boolean(c.is_public)===(clanVisibility.value==='public')));el('p',clanList,'Найдено: '+found.length);for(const c of found){const row=el('article',clanList);el('h3',row,c.name+' · '+(c.tag||'без тега'));el('p',row,c.gid+' · '+(c.is_public?'Публичная':'Скрытая')+' · '+(c.recruiting?'Набор открыт':'Набор закрыт')+' · '+c.member_count+' участников');el('p',row,'Доступ: '+(names[c.access_status]||c.access_status||'—')+' · В голосе: '+(c.avg_online??'—'));el('a',row,'Карточка клана','button').href='/clan-profile?gid='+encodeURIComponent(c.gid);if(c.is_public){const hide=el('button',row,'Скрыть из каталога');hide.type='button';hide.onclick=async()=>{if(!confirm('Скрыть карточку '+c.name+'?'))return;hide.disabled=true;try{await api('developer',{op:'hide_clan',gid:c.gid});c.is_public=0;drawClans();toast('Карточка скрыта')}catch(e){toast(e.message)}finally{hide.disabled=false}}}}}
 clanQuery.oninput=clanVisibility.onchange=drawClans
 clanLoad.onclick=async()=>{clanLoad.disabled=true;try{clanRows=await api('clan-top-all',{limit:100});drawClans()}catch(e){toast(e.message)}finally{clanLoad.disabled=false}}
 clans.addEventListener('toggle',()=>{if(clans.open&&!clanRows.length)clanLoad.click()})

 grant(null)
 const tariffs=block('Тарифы и шаблоны модулей')
 el('p',tariffs,'Шаблоны применяются к новым выдачам. Действующие доступы меняются отдельно в карточке сервера.')
 for(const tier of ['Basic','Pro']){
   const card=el('fieldset',tariffs);el('legend',card,'BUNKER '+tier);const checks={}
   for(const [key,label] of Object.entries({music:'Музыка',core:'ИИ CORE',cups:'Турниры',events:'События',tickets:'Тикеты',guests:'Гости',voice:'Голос',welcome:'Приветствие',heal9:'Восстановление структуры',automation:'Автоматизации'})){const f=el('input',el('label',card,label,'check'));f.type='checkbox';f.checked=!(d.plan_templates?.[tier]||[]).includes(key);checks[key]=f}
   const btn=el('button',card,'Сохранить шаблон');btn.type='button';btn.onclick=()=>save({op:'plan_template',plan:tier,disabled:Object.keys(checks).filter(k=>!checks[k].checked)},btn)
 }
 const cms=block('Главная страница · контент')
 const copyFields={}
 for(const [k,label] of Object.entries({headline:'Слоган',intro:'Описание проекта',world:'Описание каталога',connect:'Текст подключения'})){const f=inputField(cms,label,'textarea',k==='headline'?120:500);f.value=d.home_content?.[k]||'';copyFields[k]=f}
 const saveHome=el('button',cms,'Опубликовать тексты главной');saveHome.type='button';saveHome.onclick=()=>save({op:'home_content',...Object.fromEntries(Object.entries(copyFields).map(([k,f])=>[k,f.value]))},saveHome)
 const website=block('Объявления и обслуживание')
 const notice=inputField(website,'Объявление на всех страницах · очистите, чтобы убрать','textarea',400,false);notice.value=d.notice
 el('button',website,'Сохранить объявление').onclick=()=>save({op:'notice',notice:notice.value})
 el('button',website,d.maintenance?'Завершить обслуживание':'Включить обслуживание').onclick=()=>{if(confirm(d.maintenance?'Запустить обслуживание серверов снова?':'Приостановить работу бота на всех серверах?'))save({op:'maintenance',enabled:!d.maintenance})}
 const news=block('Новости для сайта и Штаба')
 const title=inputField(news,'Заголовок'),body=inputField(news,'Текст · до 5 строк по 160 символов','textarea',804)
 const due=inputField(news,'Время публикации · пусто для отправки сразу','datetime-local',40,false)
 const preview=el('article',news)
 title.oninput=body.oninput=()=>{preview.replaceChildren();el('h3',preview,title.value);el('p',preview,body.value)}
 for(const row of d.planned||[]){
 const slot=el('article',news);el('p',slot,new Date(row.due*1000).toLocaleString('ru')+' · '+row.title)
 el('button',slot,'Отменить публикацию').onclick=()=>save({op:'unplan',id:row.id})
 }
 el('button',news,'Опубликовать выпуск','primary').onclick=()=>{if(confirm('Опубликовать на сайте и отправить в Штаб всех активных серверов?'))save({op:'publish',due:due.value?Date.parse(due.value)/1000:0,title:title.value,body:body.value})}
 const sessions=block('Сеансы Discord')
 for(const [uid,count] of d.browsers){
 const row=el('div',sessions,'','row');el('b',row,uid+' · '+count)
 el('button',row,'Завершить').onclick=()=>{if(confirm('Завершить все сеансы '+uid+'?'))save({op:'revoke',uid})}
 }
 const logs=block('Журнал доступа и ошибок')
 for(const [time,event] of d.audit)el('p',logs,new Date(time*1000).toLocaleString('ru')+' · '+event)
}
async function inbox(target='',data=null){
 const box=data||await api('inbox',{target})
 page('BUNKER','Уведомления и поддержка')
 const layout=el('div',main,'','layout'),list=el('div',layout),body=el('article',layout)
 if(box.developer){
 el('h3',list,'Обращения')
 for(const uid of box.threads)el('button',list,uid).onclick=()=>inbox(uid).catch(trouble)
 }
 el('h3',list,'События')
 for(const a of box.alerts)el('p',list,a)
 el('h3',body,box.developer?'Диалог · '+box.target:'Написать 1lement')
 for(const msg of box.messages){
 el('small',body,(msg.sender===box.target?'Пользователь':'1lement')+' · '+new Date(msg.ts*1000).toLocaleString('ru'))
 el('p',body,msg.body)
 }
 const category=select57(body,'Тема',[['Помощь','Помощь'],['Ошибка','Ошибка'],['Установка','Установка'],['Доступ','Доступ'],['Steam','Steam']])
 const priority=select57(body,'Приоритет',[['Обычный','Обычный'],['Высокий','Высокий'],['Низкий','Низкий']])
 const text=inputField(body,'Сообщение без паролей и кодов','textarea',840)
 if(box.developer)for(const template of ['Принято в работу','Уточните шаги до ошибки. Секреты присылать не нужно.','Исправлено, проверьте ещё раз.'])action(body,template,()=>text.value=template)
 const btn=el('button',body,'Отправить','primary')
 btn.onclick=async()=>{if(!text.reportValidity()||!text.value.trim())return;btn.disabled=true;try{await inbox(box.target,await api('inbox',{target:box.target,body:'['+category.value+' · '+priority.value+'] '+text.value}))}catch(e){toast(e.message)}finally{btn.disabled=false}}
 el('button',body,'Обновить').onclick=()=>inbox(box.target).catch(trouble)
}
