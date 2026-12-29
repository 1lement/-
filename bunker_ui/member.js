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
function toast(text){Desk.toast(Desk.message(text))}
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
 if(check&&identity&&identity.uid!==me.uid&&['/panel','/servers','/account','/developer','/inbox'].includes(route)){location.reload();return}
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
const licenseLabels={music:'Музыка',core:'CORE',cups:'Турниры',events:'События',wipe_center:'WIPE CENTER',tickets:'Тикеты',guests:'Гости',voice:'Голос',welcome:'Приветствие',heal9:'Восстановление структуры',automation:'Автоматизации'}
async function developer(data){
 const d=data||await api('developer',{})
 page('1LEMENT  /  BUNKER','Панель разработчика')
 const serverId=new URLSearchParams(location.search).get('server')
 const requests=el('section',main,'','admin')
 if(serverId){
   el('a',requests,'← Все серверы','button').href='/developer'
   const current=d.records.find(r=>r.gid===serverId)
   if(!current){el('p',requests,'Сервер или заявка больше не доступны.');return}
   el('p',requests,(current.connected?(current.online?'Подключён':'Временно недоступен'):'Бот не подключён')+(current.owner?' · Владелец Discord '+current.owner:''))
   const stamp=ts=>ts?new Date(ts*1000).toLocaleString('ru'):'нет записи'
   el('p',requests,'Первая зафиксированная выдача · '+stamp(current.issued_at))
   el('p',requests,'Последнее подключение Discord · '+stamp(current.connected_at))
   grant(current)
   const historyBox=el('details',requests)
   el('summary',historyBox,'История лицензии и тарифа')
   const log=el('div',historyBox)
   const actions={basic:'Бесплатная установка',active:'Выдача или продление',paused:'Приостановка',resume:'Возобновление',rejected:'Отзыв',plan:'Тариф и модули',pro_end:'Срок PRO истёк',license_end:'Срок лицензии истёк'}
   async function fetchHistory(before){
     const result=await api('developer',{op:'license_history',gid:serverId,before})
     if(!log.isConnected)return
     if(!before)log.replaceChildren()
     if(!result.items.length)el('p',log,'Записей пока нет. История ведётся с обновления модуля 10.')
     for(const row of result.items){
       const entry=el('article',log,'','card')
       el('small',entry,new Date(row.ts*1000).toLocaleString('ru')+' · '+(row.actor==='system'?'Система':'Discord '+row.actor))
       el('h4',entry,actions[row.event]||row.event)
       const date=n=>n?new Date(n*1000).toLocaleString('ru'):'без срока'
       for(const [label,s] of [['До',row.previous],['После',row.current]]){
         if(!s.status)continue
         el('p',entry,label+' · '+(s.status==='rejected'?'Отозвана':s.status==='none'?'Нет лицензии':names[s.status])+
           (['active','expired','paused'].includes(s.status)?' · '+date(s.expires):'')+' · '+s.tier+(s.tier==='Pro'?' '+date(s.pro_until):''))
         for(const [key,title] of [['deny','Запрещено вручную'],['allow','Разрешено вручную'],['disabled','Отключено всего']])
           if(s[key]?.length)el('small',entry,title+' · '+s[key].map(k=>licenseLabels[k]||k).join(', ')+' ')
       }
       if(row.reason)el('p',entry,row.reason)
     }
     if(result.more){
       const more=networkButton(log,'Показать ещё',async()=>{await fetchHistory(result.items.at(-1).id);more.remove()})
     }
   }
   historyBox.ontoggle=()=>{if(historyBox.open&&!log.children.length)fetchHistory().catch(e=>toast(e.message))}
   if(current.permissions){
     const rights=el('details',requests)
     el('summary',rights,'Фактические права бота в Discord')
     el('p',rights,current.permissions.join(' · ')||'Нет разрешений')
   }
   return
 }
 async function save(values,button){
 if(!button&&document.activeElement?.matches('button:enabled'))button=document.activeElement
 if(button){if(button.disabled)return;button.disabled=true;button.setAttribute('aria-busy','true')}
 const home=document.querySelector('.admin .form-dock:not([hidden])')
 if(home&&values.op!=='home_content'&&!confirm('После действия правки главной страницы будут потеряны. Продолжить?')){
   if(button){button.disabled=false;button.removeAttribute('aria-busy')}
   return
 }
 try{
   const result=await api('developer',values)
   if(values.op==='home_content')document.dispatchEvent(new CustomEvent('bunker-season',{detail:values.winter}))
   await developer(result)
   toast(result.delivery_ok===false?'Доступ сохранён. ЛС не доставлено — ссылка доступна на сайте.':result.delivery_ok===true?'Ссылка отправлена в Discord':'Сохранено') }catch(e){Desk.failure(e,button?()=>button.click():null)}
 finally{if(button){button.disabled=false;button.removeAttribute('aria-busy')}}
 }
 const m=d.metrics
 const stats=el('details',main,'','fold');el('summary',stats,'Сводка и ресурсы')
 developerStats(stats,d)
 if(m)el('p',stats,'RAM · '+(m.current_ram??'—')+' МБ / Пик · '+(m.ram??'—')+' МБ / Нагрузка · '+(m.load??'—')+' / БД доступа · '+(m.access_size??'—')+' МБ / Все базы · '+m.size+' МБ / Свободно · '+m.free+' ГБ')
 const sections=el('div',main,'','admin')
 function block(name,open=false){
 const details=el('details',sections);details.open=open;el('summary',details,name)
 return details
 }
 const operations=block('Диагностика и копии')
 systemHealth(el('section',operations,'','card')).catch(e=>toast(e.message))
 const ads=block('Модерация анкет игроков');playerModeration(ads).catch(e=>toast(e.message))
 const reports=block('Жалобы на игроков и кланы')
 const queue=el('section',reports)
 reports.ontoggle=()=>{if(reports.open){queue.replaceChildren();reportQueue(queue).catch(e=>toast(e.message))}}
 ops57(operations).catch(e=>toast(e.message))
 el('a',operations,'Поддержка →','button').href='/inbox'
 el('a',operations,'Модерация идей →','button').href='/ideas'
 const manual=block('Ручная выдача доступа')
 const test=el('button',manual,'Проверить ЛС разработчика');test.type='button'
 test.onclick=async()=>{test.disabled=true;try{await api('developer',{op:'test_dm'});toast('Тестовое сообщение отправлено в Discord')}catch(e){toast(e.message)}finally{test.disabled=false}}
 function grant(item){
 const form=el('form',item?requests:manual,'','grant')
 if(item){
 el('small',form,'Лицензия · '+({none:'Не выдана',active:'Активна',rejected:'Отозвана'}[item.status]||names[item.status])+(item.expires?' · '+new Date(item.expires*1000).toLocaleString('ru'):item.status==='active'?' · бессрочно':''))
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
 const existing=item&&!['none','pending'].includes(item.status)
 el('h4',form,'Тариф и доступ к модулям')
 if(item?.plan?.legacy)el('p',form,'Старая конфигурация. Проверьте права перед сохранением. Текущий доступ сохранён.','warn')
 const plan=el('select',el('label',form,'Тариф · PRO активируется вручную'))
 for(const n of ['Basic','Pro'])plan.add(new Option('BUNKER '+n,n))
 plan.value=item?.plan?.name||'Basic'
 const disabled=el('div',form,'','module-checks')
 el('small',disabled,'Индивидуальные правила. Запреты сохраняются при окончании PRO. Разрешения сверх тарифа при истечении PRO сбрасываются.')
 const modules={}
 const moduleLabels=licenseLabels
 for(const [key,label] of Object.entries(moduleLabels)){
   const choice=el('select',el('label',disabled,label))
   choice.add(new Option('По тарифу','default'))
   choice.add(new Option('Разрешить','allow'))
   choice.add(new Option('Запретить','deny'))
   choice.value=item?.plan?.deny?.includes(key)?'deny':item?.plan?.allow?.includes(key)?'allow':'default'
   modules[key]=choice
 }
 function refreshModules(){
   for(const [k,choice] of Object.entries(modules)){
     choice.options[0].text='Тариф · '+(d.plan_templates?.[plan.value]?.includes(k)?'выкл.':'вкл.')
   }
 }
 refreshModules()
 const rules=value=>Object.keys(modules).filter(k=>modules[k].value===value)
 const tierOptions=()=>({plan:plan.value,allow:rules('allow'),deny:rules('deny'),...proOptions()})
 const proDays=inputField(form,'Продлить Pro на дней · пусто: оставить срок, 0: бессрочно','number',20,false);proDays.min=0;proDays.max=3650;proDays.step=1
 const proInfo=el('p',form,item?.plan?.pro_expired?'Срок Pro закончился. Сейчас действует Basic.':item?.plan?.pro_until?'Pro до '+new Date(item.plan.pro_until*1000).toLocaleString('ru'):'Срок Pro можно задать отдельно от общего доступа.')
 function proOptions(){return plan.value==='Pro'&&proDays.value!==''?{pro_days:proDays.valueAsNumber}:{}}
 function validPro(){return plan.value!=='Pro'||proDays.reportValidity()}
 const syncPro=()=>{proDays.parentElement.hidden=plan.value!=='Pro';proInfo.hidden=plan.value!=='Pro'&&!item?.plan?.pro_expired}
 plan.onchange=()=>{refreshModules();syncPro()};syncPro()
 if(existing){
   const note=inputField(form,'Комментарий для истории','text',200,false)
   const p=el('button',form,'Сохранить тариф и модули');p.type='button'
   p.onclick=()=>{
     if(!validPro())return
     const term=plan.value==='Pro'?(proDays.value===''&&item.plan.name==='Pro'?' · срок без изменений':proDays.valueAsNumber?' · +'+proDays.value+' дн.':' · бессрочно'):''
     if(!confirm('Сохранить '+plan.value+term+' и правила модулей для '+item.name+'? Общий срок лицензии не изменится.'))return
     save({op:'plan',gid:item.gid,updated:item.updated,base_tier:item.plan.name,reason:note.value,...tierOptions()},p)
   }
 }
 if(item?.delivered)el('p',form,'Последний доставленный выпуск · '+item.delivered)
 el('h4',form,'Лицензия BUNKER')
 if(existing)el('p',form,'Изменения тарифа сохраняются отдельно. Дни добавляются к оставшемуся сроку или отсчитываются от сегодняшнего дня, если лицензия истекла.')
 const days=inputField(form,'Срок в днях · 0 для бессрочного доступа','number');days.min=0;days.max=3650;days.step=1;days.value=30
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
 if(status==='active'&&!existing&&!validPro())return
 const warning=status==='active'?(duration?'Установить срок · '+duration+' дн.':'Выдать бессрочный доступ')+(!existing?' · '+plan.value:''):status==='paused'?'Остановить доступ. Срок лицензии продолжит идти.':item.status==='pending'?'Отклонить и архивировать заявку':'Отозвать лицензию и остановить доступ'
 if(!confirm(warning+' · '+id+'?'))return
 save({op:status==='active'&&sendOnApprove?.checked?'approve_send':'decide',gid:id,status,days:status==='active'?duration:0,reason:reason.value,updated:item?.updated,...(!existing&&status==='active'?tierOptions():{})},btn)
 }
 }
 for(const n of [30,60,90,180,365,0])decision('active',n?'+'+n+' дн.':'Бессрочно',n)
 decision('active','Свой срок',null)
 if(item?.status==='paused')networkButton(row,'Возобновить без продления',()=>save({op:'decide',gid:item.gid,status:'active',updated:item.updated,resume:true,reason:reason.value}))
 if(item?.status==='active')decision('paused','Приостановить доступ',0)
 if(item&&!['none','rejected'].includes(item.status))decision('rejected',item.status==='pending'?'Отклонить заявку':'Отозвать доступ',0)
 form.onsubmit=e=>e.preventDefault()
 }
 const filter=inputField(requests,'Название Discord или ID','search',100,false)
 const statusFilter=el('select',el('label',requests,'Серверы'))
 for(const [v,t] of [['','Подключённые'],['active','Активная подписка'],['inactive','Неактивная подписка'],['Basic','BASIC'],['Pro','PRO'],['offline','Без бота'],['pending','Заявки · '+d.records.filter(r=>r.status==='pending').length]])statusFilter.add(new Option(t,v))
 const grid=el('div',requests,'','server-cards')
 function filterRecords(){
   const q=filter.value.trim().toLowerCase(),v=statusFilter.value
   grid.replaceChildren()
   for(const r of d.records){
     if(!(r.name+' '+r.gid).toLowerCase().includes(q))continue
     if(v==='pending'?r.status!=='pending':v==='offline'?r.connected||r.status==='pending':!r.connected)continue
     if(v==='active'&&r.status!=='active'||v==='inactive'&&r.status==='active'||['Basic','Pro'].includes(v)&&r.plan.name!==v)continue
     const card=el('a',grid,'','card')
     card.href='/developer?server='+encodeURIComponent(r.gid);card.target='_blank';card.rel='noopener'
     el('strong',card,r.name||r.gid)
     el('small',card,(r.connected?(r.online?'В сети':'Недоступен'):'Нет подключения')+' · '+r.gid)
     el('span',card,r.plan.name.toUpperCase()+' · '+(r.status==='active'?'Активна':r.status==='pending'?'Заявка':r.status==='none'?'Неактивна':r.status==='rejected'?'Отозвана':names[r.status])+(r.expires?' · '+new Date(r.expires*1000).toLocaleDateString('ru'):''))
     if(r.plan.name==='Pro'&&r.plan.pro_until)el('small',card,'PRO до '+new Date(r.plan.pro_until*1000).toLocaleDateString('ru'))
     if(r.plan.legacy)el('small',card,'Проверить старый тариф')
   }
   if(!grid.children.length)el('p',grid,'Серверов по этому фильтру нет.')
 }
 filter.oninput=statusFilter.onchange=filterRecords
 filterRecords()
 const clans=block('Каталог кланов · управление')
 const clanQuery=inputField(clans,'Поиск по названию, тегу или ID','search',100,false)
 const clanVisibility=el('select',el('label',clans,'Публичность'));for(const [v,t] of [['all','Все'],['public','Публичные'],['private','Скрытые']])clanVisibility.add(new Option(t,v))
 const clanLoad=el('button',clans,'Обновить серверы и карточки');clanLoad.type='button';const clanList=el('div',clans)
 let clanRows=[]
 function drawClans(){clanList.replaceChildren();const q=clanQuery.value.trim().toLowerCase();const found=clanRows.filter(c=>(c.name+' '+(c.tag||'')+' '+c.gid).toLowerCase().includes(q)&&(clanVisibility.value==='all'||Boolean(c.is_public)===(clanVisibility.value==='public')));el('p',clanList,'Найдено: '+found.length);for(const c of found){const row=el('article',clanList);el('h3',row,c.name+' · '+(c.tag||'без тега'));el('p',row,c.gid+' · '+(c.is_public?'Публичная':'Скрытая')+' · '+(c.recruiting?'Набор открыт':'Набор закрыт')+' · '+c.member_count+' участников');el('p',row,'Доступ: '+(names[c.access_status]||c.access_status||'—')+' · В голосе: '+(c.avg_online??'—'));el('a',row,'Карточка клана','button').href='/clan-profile?gid='+encodeURIComponent(c.gid);if(c.is_public){const hide=el('button',row,'Скрыть из каталога');hide.type='button';hide.onclick=()=>Desk.run(hide,async()=>{if(!confirm('Скрыть карточку '+c.name+'?'))return;await api('developer',{op:'hide_clan',gid:c.gid});c.is_public=0;drawClans();toast('Карточка скрыта')})}}}
 clanQuery.oninput=clanVisibility.onchange=drawClans
 clanLoad.onclick=()=>Desk.run(clanLoad,async()=>{
   const sk=Desk.skeleton(clanList)
   try{clanRows=await api('clan-top-all',{limit:100});drawClans()}finally{sk.remove()}
 })
 clans.addEventListener('toggle',()=>{if(clans.open&&!clanRows.length)clanLoad.click()})

 grant(null)
 const tariffs=block('Тарифы и шаблоны модулей')
 el('p',tariffs,'Шаблоны применяются к новым выдачам. Действующие доступы меняются отдельно в карточке сервера.')
 for(const tier of ['Basic','Pro']){
   const card=el('fieldset',tariffs);el('legend',card,'BUNKER '+tier);const checks={}
   for(const [key,label] of Object.entries({music:'Музыка',core:'ИИ CORE',cups:'Турниры',events:'События',wipe_center:'WIPE CENTER',tickets:'Тикеты',guests:'Гости',voice:'Голос',welcome:'Приветствие',heal9:'Восстановление структуры',automation:'Автоматизации'})){const f=el('input',el('label',card,label,'check'));f.type='checkbox';f.checked=!(d.plan_templates?.[tier]||[]).includes(key);checks[key]=f}
   const btn=el('button',card,'Сохранить шаблон');btn.type='button';btn.onclick=()=>save({op:'plan_template',plan:tier,disabled:Object.keys(checks).filter(k=>!checks[k].checked)},btn)
 }
 const cms=block('Главная страница · контент')
 const copyFields={}
 for(const [k,label] of Object.entries({headline:'Слоган',intro:'Описание проекта',world:'Описание каталога',connect:'Текст подключения'})){const f=inputField(cms,label,'textarea',k==='headline'?120:500);f.value=d.home_content?.[k]||'';copyFields[k]=f}
 const season=toggleControl(cms,'Зимнее оформление для посетителей',d.home_content?.winter!==false,()=>{})
 el('p',cms,'Используется на всём портале. Личный выбор посетителя в меню со снежинкой имеет приоритет.')
 const seasonDock=Desk.draft(cms,event=>{
   if(!Desk.valid(cms))return
   return save({op:'home_content',winter:season.checked,...Object.fromEntries(Object.entries(copyFields).map(([k,f])=>[k,f.value]))},event.currentTarget)
 },()=>{
   for(const [k,f] of Object.entries(copyFields))f.value=d.home_content?.[k]||''
   season.checked=d.home_content?.winter!==false
 },'Опубликовать тексты и оформление')
 sections.append(seasonDock)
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
 el('button',news,'Опубликовать выпуск','primary').onclick=()=>{if(Desk.valid(news)&&confirm('Опубликовать на сайте и отправить в Штаб всех активных серверов?'))save({op:'publish',due:due.value?Date.parse(due.value)/1000:0,title:title.value,body:body.value})}
 const sessions=block('Сеансы Discord')
 for(const [uid,count] of d.browsers){
 const row=el('div',sessions,'','row');el('b',row,uid+' · '+count)
 el('button',row,'Завершить').onclick=()=>{if(confirm('Завершить все сеансы '+uid+'?'))save({op:'revoke',uid})}
 }
 const logs=block('Журнал доступа и ошибок')
 for(const [time,event] of d.audit)el('p',logs,new Date(time*1000).toLocaleString('ru')+' · '+event)
}
async function inbox(request){
 const initial=Number(new URLSearchParams(location.search).get('ticket'))
 if(!request)page('BUNKER','Обращения')
 const loading=Desk.skeleton(main)
 const box=await api('inbox',request||(initial?{op:'read',ticket:initial}:{})).finally(()=>loading.remove())
 const t=box.current,admin=box.developer,q=box.queue
 history.replaceState(null,'',t?'/inbox?ticket='+t.id:'/inbox')
 page('BUNKER  /  ПОДДЕРЖКА',admin?'Обращения пользователей':'Мои обращения')
 const root=el('section',main,'','ticket09')
 const stamp=ts=>new Date(ts*1000).toLocaleString('ru')
 const open=(node,text,data,cls)=>networkButton(node,text,()=>inbox(data),cls)
 const queues=el('div',root,'','server-cards')
 for(const [key,title] of [['active','Активные'],['closed','Закрытые']]){
   const btn=open(queues,title+' · '+box.counts[key],{queue:key})
   btn.setAttribute('aria-pressed',String(q===key))
 }
 function compose(parent){
   const form=el('form',parent,'','card')
   let subject,category,priority
   if(!t){
     subject=inputField(form,'Название обращения','text',100)
     category=select57(form,'Тема',['Помощь','Ошибка','Установка','Доступ','Steam'].map(k=>[k,k]))
     priority=select57(form,'Приоритет',['Обычный','Высокий','Низкий'].map(k=>[k,k]))
   }
   const text=inputField(form,'Сообщение без паролей и кодов','textarea',900)
   if(admin)for(const template of ['Принято в работу','Уточните шаги до ошибки. Секреты присылать не нужно.','Исправлено, проверьте ещё раз.'])networkButton(form,template,()=>text.value=template)
   const btn=el('button',form,t?'Отправить ответ':'Создать обращение','primary')
   form.onsubmit=async e=>{
     e.preventDefault()
     if(btn.disabled||!Desk.valid(form))return
     btn.disabled=true
     try{await inbox(t?{op:'reply',ticket:t.id,body:text.value}:{op:'create',subject:subject.value,category:category.value,priority:priority.value,body:text.value});toast(t?'Ответ отправлен':'Обращение создано')}
     catch(err){Desk.failure(err,()=>btn.click())}finally{btn.disabled=false}
   }
 }
 if(t){
   const thread=el('article',root,'','card')
   el('h3',thread,'№'+t.id+' · '+t.subject)
   el('small',thread,[t.category,t.priority,admin?'Discord '+t.uid:'',t.closed?'Закрыто '+stamp(t.closed):'Активно'].filter(Boolean).join(' · '))
   for(const m of box.messages){
     const msg=el('section',thread,'',m.sender===t.uid?'question':'answer')
     el('small',msg,(m.sender===t.uid?(admin?'Пользователь':'Вы'):'Разработчик')+' · '+stamp(m.ts))
     el('p',msg,m.body)
   }
   if(!t.closed)compose(thread)
   else el('p',thread,'Обращение закрыто. Переписка доступна для чтения.')
   open(thread,'Обновить',{op:'read',ticket:t.id})
   if(!t.closed||admin)networkButton(thread,t.closed?'Открыть снова':'Закрыть обращение',async()=>{
     if(t.closed||confirm('Закрыть обращение №'+t.id+'?'))await inbox({op:t.closed?'reopen':'close',ticket:t.id})
   })
 }else{
   if(!admin){
     const create=el('details',root,'','fold');el('summary',create,'＋ Новое обращение')
     create.open=!box.counts.active&&!box.counts.closed;compose(create)
   }
   if(!q)el('p',root,'Выберите очередь обращений.')
   else if(!box.tickets.length)el('p',root,q==='active'?'Нет активных обращений.':'Нет закрытых обращений.')
   for(const row of box.tickets){
     const btn=open(root,'№'+row.id+' · '+row.subject,{op:'read',ticket:row.id})
     btn.classList.add('ticket-row')
     el('small',btn,[row.category,row.priority,admin?'Discord '+row.uid:'',stamp(row.updated)].filter(Boolean).join(' · '))
   }
 }
 const step=t?80:30
 const nav=offset=>({queue:q,offset,...(t?{op:'read',ticket:t.id}:{})})
 if(box.offset)open(root,'Новее',nav(Math.max(0,box.offset-step)))
 if(box.more)open(root,'Ранее',nav(box.offset+step))
 const alerts=el('details',main,'','fold');el('summary',alerts,'Уведомления · '+box.alerts.length)
 for(const a of box.alerts)el('p',alerts,a)
}
