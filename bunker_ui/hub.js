const hubTabs={clanprofile:'Карточка клана в топе',roster:'Участники',recruit:'Заявки и набор',recruit_archive:'Архив заявок',schedule:'Календарь',reports:'Явка и отряды',rust:'Rust и вайпы',safe:'Права сейфа',theme:'Стиль Discord',seasons:'Сезоны'}
async function clanProfileEditor(root){
 const current=await api('clan-profile',{op:'get',gid:activeGuild})
 root.replaceChildren()
 const visibility=el('div',root,'','clan-publication-state')
 const state=el('strong',visibility)
 function reflectVisibility(){
  state.textContent=current.is_public?'Опубликовано в каталоге':'Черновик · не опубликовано'
  visibility.classList.toggle('published',Boolean(current.is_public))
 }
 reflectVisibility()
 const fields={}
 const identity=pane(root,'Клан и сервер')
 const identityGrid=el('div',identity,'','setting-grid')
 const description=pane(root,'Описание и условия')
 const links=el('details',root,'','fold setting-box');el('summary',links,'Контакты и изображения')
 for(const [key,label,values] of [['region','Регион',['','EU','RU/CIS','NA','SA','ASIA','OCE','OTHER']],['server_type','Тип сервера',['','Vanilla','x2','x3','x5+','Modded','Other']]]){
   const f=el('select',el('label',identityGrid,label));for(const v of values)f.add(new Option(v||'Не указан',v));f.value=current[key]||'';fields[key]=f
 }
 for(const [key,label,limit,kind,source] of [
   ['name','Название клана',60,'text'],['tag','Тег',12,'text'],
   ['description','Описание клана',900,'textarea'],['requirements','Требования к игрокам',500,'textarea'],['achievements','Достижения',500,'textarea'],
   ['wipe_schedule','Расписание вайпов',100,'text'],['invite','Инвайт Discord',200,'text','invite_link'],
   ['contact','Контакт Discord',100,'text','contact_discord'],['specialization','Специализация',100,'text'],
   ['social_links','Соцсети',300,'text'],['logo_url','URL логотипа',300,'text'],['banner_url','URL баннера',300,'text']
 ]){
   const parent=['name','tag','wipe_schedule','specialization'].includes(key)?identityGrid:
     ['invite','contact','social_links','logo_url','banner_url'].includes(key)?links:description
   const f=inputField(parent,label,kind,limit,key==='name'||key==='tag');f.value=current[source||key]||'';fields[key]=f
 }
 const recruiting=toggleControl(identity,'Набор открыт (Discord и каталог)',current.recruiting!==0,()=>{})
 const more=el('details',root,'','fold');el('summary',more,'Синхронизация с Discord')
 el('p',more,'Возраст, часы, состав, голосовая активность и текст панели синхронизируются с Discord. Черновики не видны в топе.')
 el('a',more,'Настроить панель набора','button').href='/panel?section=clan'
 const controls=el('div',root)
 controls.append(...[...root.children].filter(x=>x!==controls))
 root.classList.add('split-preview')
 const mock=Desk.preview(root,'Карточка клана')
 function renderCard(){
   mock.replaceChildren()
   const c=Object.fromEntries(Object.entries(fields).map(([k,f])=>[k,f.value.trim()]))
   for(const k of ['banner_url','logo_url'])if(/^https:\/\/cdn\.discordapp\.com\//i.test(c[k])){
     const image=el('img',mock,'','profile-'+k);image.alt='';image.src=c[k];image.onerror=()=>image.remove()
   }
   el('strong',mock,(c.tag?'['+c.tag+'] ':'')+(c.name||'Название клана'))
   el('small',mock,[c.region,c.server_type,recruiting.checked?'Набор открыт':'Набор закрыт'].filter(Boolean).join(' · '))
   for(const k of ['description','specialization','requirements','achievements','wipe_schedule','contact','social_links','invite'])if(c[k])el('p',mock,c[k])
 }
 renderCard();controls.addEventListener('input',renderCard)
 const toolbar=el('div',controls,'','clan-publish-actions'),status=el('p',toolbar);status.setAttribute('role','status')
 const save=el('button',toolbar,current.is_public?'Сохранить изменения':'Сохранить и опубликовать','primary');save.type='submit'
 const draft=action(toolbar,current.is_public?'Скрыть из каталога':'Сохранить черновик',()=>persist(false))
 const profile=el('a',toolbar,'Открыть карточку','button');profile.href='/clan-profile?gid='+encodeURIComponent(activeGuild)
 const directory=el('a',toolbar,'Открыть топ кланов','button');directory.href='/clan-top'
 directory.hidden=!current.is_public
 Desk.draft(root,()=>root.requestSubmit(save),()=>clanProfileEditor(root),'Сохранить и опубликовать')
 root.onsubmit=e=>{e.preventDefault();persist(true)}
 async function persist(publish){
   if(save.disabled||!Desk.valid(root))return
   if(publish&&!current.is_public&&!confirm('Опубликовать карточку клана в публичном каталоге?'))return
   if(!publish&&current.is_public&&!confirm('Скрыть карточку клана из каталога?'))return
   const data=Object.fromEntries(Object.entries(fields).map(([k,f])=>[k,f.value.trim()]))
   if(data.invite&&!inviteHref(data.invite)){status.textContent='Проверьте ссылку Discord.';Desk.invalid(fields.invite,'Укажите приглашение Discord.');Desk.focusField(fields.invite);return}
   fields.invite.removeAttribute('aria-invalid')
   save.disabled=draft.disabled=true;save.setAttribute('aria-busy','true')
   try{
     const result=await api('clan-profile',{op:'save',...data,edit_revision:current.edit_revision,is_public:publish,recruiting:recruiting.checked})
     current.edit_revision=result.edit_revision
     current.is_public=result.is_public
     reflectVisibility()
     save.textContent=current.is_public?'Сохранить изменения':'Сохранить и опубликовать'
     draft.textContent=current.is_public?'Скрыть из каталога':'Сохранить черновик'
     directory.hidden=!current.is_public
     root.dispatchEvent(new CustomEvent('revision',{detail:result.rev??undefined}))
     status.textContent=current.is_public?'Карточка опубликована и доступна в топе.':'Сохранено. Карточка скрыта из топа.'
     try{if(root.isConnected)root.dispatchEvent(new CustomEvent('refresh-config',{detail:await api('state')}))}
     catch{status.textContent+=' Обновите панель перед изменением других настроек.'}
   }catch(e){status.textContent=Desk.message(e)}
   finally{save.disabled=draft.disabled=false;save.removeAttribute('aria-busy')}
 }
}
async function hub(root,tab,d){
 if(tab==='clanprofile')return clanProfileEditor(root)
 root.onsubmit=e=>e.preventDefault()
 if(!d)d=await api('hub',{})
 root.replaceChildren()
 const v=structuredClone(d.config)
 const date=n=>n?new Date(n*1000).toLocaleString('ru'):'—'
 const when=val=>val?Math.round(Date.parse(val)/1000):0
 const str=t=>el('p',root,t)
 const title=t=>el('h3',root,t)
 function field(label,val='',type='text',parent=root){
 const f=inputField(parent,label,type,900,false)
 if(type==='datetime-local')f.value=val?new Date(val*1000-new Date(val*1000).getTimezoneOffset()*60000).toISOString().slice(0,16):''
 else if(type==='checkbox')f.checked=!!val
 else f.value=val
 return f
 }
 function select(label,opts,parent=root){
 const sel=el('select',el('label',parent,label))
 for(const o of opts)sel.add(new Option(o[1],o[0]))
 return sel
 }
 function button(label,fn,parent=root){
 const b=el('button',parent,label);b.type='button'
 b.onclick=()=>Desk.run(b,fn)
 return b
 }
 function section(label,parent=root){
 const x=el('details',parent,'','fold');el('summary',x,label);return x
 }
 async function save(op,value,view){
 if(!confirm('Сохранить изменения для этого сервера?'))return
 const next=await api('hub',{op,value,rev:d.rev,safeRev:d.safeRev})
 view?.close(true)
 const y=scrollY
 root.dispatchEvent(new Event('clean'))
 const state=await api('state')
 if(state.gid!==activeGuild){location.reload();return}
 dashboard(state);requestAnimationFrame(()=>scrollTo(0,y));toast(next.warning||'Сохранено')
 }
 function config(map){
 for(const [k,[label,kind]] of Object.entries(map)){
 const f=field(label,v[k],kind)
 f.oninput=()=>v[k]=kind==='checkbox'?f.checked:kind==='number'?f.valueAsNumber:kind==='datetime-local'?when(f.value):f.value
 }
 button('Сохранить настройки',()=>save('config',v)).className='primary'
 }
 if(tab==='roster'){
 const q=field('Поиск по имени или ID'),list=el('div',root)
 function draw(){
 list.replaceChildren()
 const found=d.memberList.filter(([u,n])=>(u+n).toLowerCase().includes(q.value.toLowerCase()))
 el('small',list,'Участников · '+found.length)
 let limit=0
 function more(){
 for(const [key,n] of found.slice(limit,limit+40)){
 const entry=action(list,n+' · '+key,inspect,'open-row')
 async function inspect(){
 const view=Desk.drawer(n),row=view.box
 const loading=Desk.skeleton(row)
 try{
 const m=await api('hub',{op:'person',key})
 loading.remove()
 if(!row.isConnected)return
 if(route!=='/demo'){const box=el('div',row);card08(box,activeGuild,key).catch(()=>el('small',box,'Карточка клана недоступна'))}
 action(row,'Скопировать ID',()=>navigator.clipboard.writeText(String(key)).then(()=>toast('ID скопирован')).catch(()=>toast('ID · '+key)))
 const avatar=el('img',row);avatar.width=56;avatar.alt='';avatar.src=m.avatar
 el('p',row,'На сервере с '+date(m.joined)+'\nРоли · '+m.roles.join(', ')+'\nSteam · '+(m.steam||'—')+'\nАктивные дела · '+(m.cases.join(', ')||'—'))
 el('p',row,m.stats.bp+' BP · '+m.stats.xp+' XP · '+m.stats.scrap+' скрапа\nСборы · '+m.stats.events+' / Пропуски · '+m.stats.miss)
 if(m.progress?.badges){
 el('p',row,'Ступень '+m.progress.tier+'/10 · Голос за неделю '+m.progress.minutes+' мин · '+(m.progress.badges.join(' / ')||'Пока без достижений'))
 if(m.leave*1000>Date.now())el('p',row,'Отпуск до '+date(m.leave))
 for(const [day,msg,sec] of [...m.recent].reverse())el('div',row,day+' · '+msg+' сообщ. · '+Math.round(sec/60)+' мин')
 }
 const note=field('Заметка владельца',m.note,'textarea',row)
 button('Сохранить заметку',()=>save('note',{key,note:note.value},view),row)
 const job=select('Специализация',m.jobs.map(n=>[n,n]),row)
 for(const add of [true,false])button(add?'Назначить':'Снять',()=>save('role',{key,job:job.value,add},view),row)
 el('p',section('Операции и история ролей',row),[...m.changes,...m.log].join('\n')||'Записей пока нет.')
 }catch(e){loading.remove();if(row.isConnected)Desk.empty(row,'Не удалось открыть карточку',Desk.message(e),'Повторить',()=>{view.close(true);entry.click()})}
 }
 }
 limit+=40
 if(limit<found.length){const next=button('Показать ещё',()=>{next.remove();more()},list)}
 }
 more()
 }
 q.oninput=draw;draw()
 }else if(tab==='recruit'||tab==='recruit_archive'){
 const archived=tab==='recruit_archive'
 const nav=el('div',root,'','recruit-tabs')
 for(const [key,label] of [['recruit','Активный отбор'],['recruit_archive','Архив заявок']]){
   const a=el('a',nav,label,key===tab?'button primary':'button');a.href='/panel?section='+key
   if(key===tab)a.setAttribute('aria-current','page')
 }
 const setup=el('a',nav,'Настройки анкеты','button');setup.href='/panel?section=intake'
 const query=field('Поиск кандидата','','search')
 const cards=[]
 const filter=()=>{for(const [row,search] of cards)row.hidden=!search.toLowerCase().includes(query.value.trim().toLowerCase())}
 query.oninput=filter
 const webPane=pane(root,'Заявки с сайта')
 const webQueue=el('div',webPane,'','recruit-list'),sk=Desk.skeleton(webQueue)
 try{
 const rows=(await api('clan-applications',{clan_gid:activeGuild,archive:archived})).filter(z=>(z.status!=='pending')===archived)
 sk.remove()
 if(!rows.length)Desk.empty(webQueue,archived?'Архив сайта пуст':'Нет активных заявок с сайта',archived?'Здесь будут завершённые заявки.':'Новые анкеты появятся автоматически.')
 for(const z of rows){
   const title='#'+z.id+' · '+(z.applicant_name||'Кандидат')
   const state=({pending:'Ожидает решения',approved:'Одобрено',rejected:'Отклонено'})[z.status]||z.status
   const btn=action(webQueue,title+' · '+state,()=>{
     const view=Desk.drawer(title),item=view.box
     el('p',item,z.message,'application-answers');el('small',item,state+' · '+date(z.created))
     if(z.status!=='pending'){el('p',item,'Решение · '+date(z.updated));if(z.reason)el('p',item,'Комментарий: '+z.reason)}
     if(z.status!=='pending')return
     const reason=inputField(item,'Комментарий к решению','text',300,false)
     for(const [status,label] of [['approved','Одобрить'],['rejected','Отклонить']]){
       const btn=button(label,async()=>{
         if(item.inert||!Desk.valid(item)||!confirm(label+' заявку '+title+'?'))return
         item.inert=true
         try{
           await api('clan-decide',{id:z.id,status,reason:reason.value})
           view.close(true);toast('Решение сохранено')
           const y=scrollY
           await hub(root,tab);scrollTo(0,y)
         }finally{item.inert=false}
       },item)
       if(status==='approved')btn.className='primary'
     }
   },'open-row')
   cards.push([btn,[z.applicant_name,z.id,z.message,state].join(' ')])
 }
 }catch(e){sk.remove();Desk.empty(webQueue,'Заявки с сайта',Desk.message(e),'Повторить',()=>hub(root,tab).catch(e=>Desk.failure(e)))}
 const discordPane=pane(root,'Заявки из Discord')
 const discordRows=archived?(d.application_archive||d.applications.filter(z=>z.closed)):d.applications.filter(z=>!z.closed)
 const stage=select('Этап',archived?[['all','Все решения'],['approved','Принято'],['rejected','Другие решения']]:[['all','Все этапы'],['new','Новые'],['interview','Собеседование']],discordPane)
 const discordCards=[]
 const applyFilters=()=>{filter();for(const [row,z] of discordCards){
   const key=archived?(String(z.signal).startsWith('Принят')?'approved':'rejected'):(z.interview?'interview':'new')
   if(stage.value!=='all'&&stage.value!==key)row.hidden=true
 }}
 query.oninput=applyFilters;stage.onchange=applyFilters
 if(!discordRows.length)Desk.empty(discordPane,archived?'Архив Discord пуст':'Нет активных заявок Discord',archived?'Здесь будут завершённые заявки.':'Новые анкеты появятся автоматически.')
 for(const z of discordRows){
 const caption='#'+z.id+'  '+z.name+' · '+z.signal
 const btn=action(discordPane,caption,()=>{
 const view=Desk.drawer(caption),row=view.box
 el('p',row,z.summary+'\nЗа · '+z.poll.filter(n=>n===1).length+' / Против · '+z.poll.filter(n=>n===-1).length,'application-answers')
 if(z.closed)el('small',row,[z.finished?'Завершено · '+date(z.finished):'',z.reviewer?'Решение · '+z.reviewer:''].filter(Boolean).join(' · '))
 if(z.trial)el('p',row,'Проверить испытательный срок · '+date(z.trial))
 if(!z.closed){
 const t=field('Время собеседования · местное',z.interview,'datetime-local',row)
 t.required=true
 button('Назначить',()=>Desk.valid(row)&&save('interview',{key:z.id,when:when(t.value)},view),row)
 }
 },'open-row')
 cards.push([btn,[z.name,z.id,z.summary,z.signal].join(' ')]);discordCards.push([btn,z])
 }
 const details=el('details',root,'','fold compact-changes')
 el('summary',details,'Статистика решений штаба и условия приёма')
 el('p',details,Object.entries(d.staff).map(([k,n])=>k+' — '+n).join(', ')||'Нет решений Discord')
 el('p',details,'Пауза после отказа: '+(v.cooldown?v.cooldown+' ч':'отключена')+' · одинакова для сайта и Discord.')
 el('a',details,'Редактировать анкету и условия','button').href='/panel?section=intake'
 applyFilters()
 }else if(tab==='schedule'){
 for(const r of d.calendar){
 const row=section(r.name+' · '+date(r.next))
 el('p',row,r.kind+' · '+(r.repeat?'Каждые '+r.repeat+' дн.':'Однократно'))
 button('Убрать из расписания',()=>save('stop',{key:r.id}),row)
 }
 if(d.calendar_problem)el('p',root,d.calendar_problem,'warn')
 str('Время вводится в вашем часовом поясе. До старта должно оставаться хотя бы 30 секунд. Опубликованные сборы отменяются отдельно через Discord. Для обязательного сбора нужно минимум два часа до старта и тип со штрафом.')
 const name=field('Название'),kind=select('Тип',d.kinds.map(v=>[v,v])),next=field('Дата и время',null,'datetime-local'),duration=field('Минут · 1–720',60,'number'),size=field('Мест · 1–500',25,'number'),repeat=select('Повтор',[[0,'Один раз'],[1,'Каждый день'],[7,'Каждую неделю']]),room=select('Голосовой канал',[['Рейд','Рейд'],['База','База']]),must=field('Обязательная явка',false,'checkbox')
 name.required=next.required=duration.required=size.required=true
 Object.assign(duration,{min:1,max:720});Object.assign(size,{min:1,max:500})
 const addEvent=button('Добавить сбор',()=>Desk.valid(root)&&save('calendar',{name:name.value,kind:kind.value,next:when(next.value),duration:+duration.value,size:+size.value,repeat:+repeat.value,room:room.value,must:must.checked}))
 addEvent.className='primary'
 addEvent.disabled=!!d.calendar_problem
 title('Экстренный сбор')
 config({alarm:['Пауза между тревогами в секундах · 30–3600','number'],repeat:['Повторить тревогу через 1–45 минут · 0 выключает','number']})
 }else if(tab==='reports'){
 if(!d.events.length)Desk.empty(root,'Сборов пока нет','Назначьте первый сбор в календаре.','Создать сбор',()=>location.assign('/panel?section=schedule'),'CalendarDays')
 for(const e of d.events){
 const row=section('#'+e.id+' · '+e.kind+' · '+date(e.start))
 el('p',row,e.name+' · '+(e.cancel?'Отменён':e.closed?'Завершён':'Активен')+'\nЗачтено · '+e.attended+' из '+e.invited+' приглашённых')
 Desk.progress(row,e.attended,e.invited,'Явка')
 if(!e.closed&&e.people.length){
 const sel=select('Участник',e.people.map(u=>[u.uid,u.name]),row),team=field('Отряд и должность','','text',row)
 button('Назначить',()=>save('team',{key:e.id,user:sel.value,team:team.value}),row)
 }
 for(const u of e.people)el('p',row,[u.name,u.team,u.vote,u.reason,u.response!=null?'Ответ через '+Math.max(0,u.response)+' с':'',u.late!=null?'Вход через '+u.late+' с':'',Math.floor(u.seconds/60)+' мин',u.credited?'Зачёт':''].filter(Boolean).join(' · '))
 }
 }else if(tab==='rust'){
 if(location.pathname!=='/demo')el('a',root,'Открыть WIPE CENTER','button').href='/panel?section=wipe_center'
 for(const m of Object.values(d.monitor)){
 title(m.name)
 str(m.status==='unknown'?'Данные недоступны':m.status+' · '+m.players+'/'+m.max+' · Очередь '+m.queue+' · '+m.map)
 if(m.history?.length){
 const chart=el('div',root,'','chart')
 if(m.history.length)str('Последние '+m.history.length+' замеров · мин. '+Math.min(...m.history)+' / пик '+Math.max(...m.history)+' / среднее '+Math.round(m.history.reduce((a,b)=>a+b,0)/m.history.length))
 for(const n of m.history){const bar=el('button',chart);bar.title=n;bar.type='button';bar.onclick=()=>toast('Игроки · '+n);bar.style.height=Math.max(2,98*n/Math.max(1,Number(m.max)||Number(m.last_good?.max)||Math.max(...m.history)))+'%'}
 }
 str('Проверено · '+date(m.time))
 }
 str('Обновление раз в 5 минут. Изменения статуса и свободные места — в «сборы». Публикация вайпа — вручную в WIPE CENTER.')
 config({servers:['ID серверов BattleMetrics · до 4 через пробел']})
 }else if(tab==='safe'){
 str('Коды доступны только в Discord. Ограничение дополняет общие роли сейфа. Пустой список закрывает объект для всех, кроме руководства.')
 if(!d.objects.length)str('Добавьте объект через /codes.')
 for(const o of d.objects){
 const row=section((o.base||'Общий доступ')+' · '+o.name)
 const base=field('База',o.base,'text',row),users=field('ID участников через пробел',o.users.join(' '),'textarea',row),end=field('До какого времени · пусто для постоянного доступа',o.until,'datetime-local',row)
 button('Ограничить',()=>save('object',{key:o.id,base:base.value,users:users.value.trim().split(/\s+/).filter(Boolean),until:when(end.value)}),row)
 if(o.base)button('Вернуть общий доступ',()=>save('object',{key:o.id,clear:true}),row)
 }
 }else if(tab==='theme'){
 if(location.pathname!=='/demo'){const studio=el('section',root,'','card');panelStyleEditor(studio,activeGuild).catch(e=>el('p',studio,e.message==='403'?'Индивидуальные панели, кнопки и собственные GIF доступны в Pro.':'Не удалось загрузить расширенный редактор.'))}
 str('В приветствии и прощании доступны {user} и {server}. Пустой текст возвращает стандартный вариант.')
 config({title:['Заголовок штаба'],color:['Цвет карточки Rust','color'],welcome:['Приветствие','textarea'],farewell:['Прощание','textarea'],rules:['Текст над панелью устава','textarea'],gif:['GIF на постоянных панелях и сборах','checkbox']})
 const preview=el('div',root,'','embed')
 function update(){preview.style.borderColor=v.color;preview.textContent=v.title+' · '+(v.welcome||'Добро пожаловать!').replaceAll('{user}','Игрок').replaceAll('{server}','BUNKER')}
 root.addEventListener('input',update);update()
 button('Вернуть стандартное оформление',()=>{for(const k of ['title','color','welcome','farewell','rules','gif'])v[k]=d.defaults[k];return save('config',v)})
 }else if(tab==='seasons'){
 for(const s of d.seasons)el('p',section(s.name+' · '+s.count+' участников'),s.top.map(([n,v])=>n+' · '+v+' BP').join('\n'))
 str('Автоматический сезон меняется в первый четверг месяца. Дата вайпа в разделе Rust отвечает только за напоминания. Награды за места сохраняются.')
 config({bonus:['Награда за явку на новых сборах · 0–300%','number'],reset:['Сбрасывать сезонную статистику и BP','checkbox']})
 }
}
