const hubTabs={clanprofile:'Карточка клана в топе',roster:'Участники',recruit:'Заявки и набор',schedule:'Календарь',reports:'Явка и отряды',rust:'Rust и вайпы',safe:'Права сейфа',theme:'Стиль Discord',seasons:'Сезоны'}
async function clanProfileEditor(root){
 const current=await api('clan-profile',{op:'get',gid:activeGuild})
 root.replaceChildren()
 el('p',root,'Публичная карточка в каталоге. Состав и голосовая активность синхронизируются из Discord автоматически.')
 const fields={}
 for(const [key,label,values] of [['region','Регион',['','EU','RU/CIS','NA','SA','ASIA','OCE','OTHER']],['server_type','Тип сервера',['','Vanilla','x2','x3','x5+','Modded','Other']]]){
   const f=el('select',el('label',root,label));for(const v of values)f.add(new Option(v||'Не указан',v));f.value=current[key]||'';fields[key]=f
 }
 for(const [key,label,limit,kind,source] of [
   ['name','Название клана',100,'text'],['tag','Тег',20,'text'],
   ['description','Описание клана',900,'textarea'],['requirements','Требования к игрокам',500,'textarea'],['achievements','Достижения',500,'textarea'],
   ['wipe_schedule','Расписание вайпов',100,'text'],['invite','Инвайт Discord',200,'text','invite_link'],
   ['contact','Контакт Discord',100,'text','contact_discord'],['specialization','Специализация',100,'text'],
   ['social_links','Соцсети',300,'text'],['logo_url','URL логотипа',300,'text'],['banner_url','URL баннера',300,'text']
 ]){
   const f=inputField(root,label,kind,limit,false);f.value=current[source||key]||'';fields[key]=f
 }
 const recruiting=el('input',el('label',root,'Набор открыт (Discord и каталог)','check'));recruiting.type='checkbox';recruiting.checked=current.recruiting!==0
 const visible=el('input',el('label',root,'Показывать в Топе кланов','check'));visible.type='checkbox'
 visible.checked=Boolean(current.is_public)
 el('p',root,'Возраст, часы и текст панели автоматически синхронизируются из настроек Discord.');el('a',root,'Настроить панель набора','button').href='/panel?section=clan'
 const toolbar=el('div',root,'','savebar'),status=el('p',toolbar);status.setAttribute('role','status')
 const save=el('button',toolbar,'Сохранить карточку','primary')
 if(current.gid)el('a',toolbar,'Открыть карточку','button').href='/clan-profile?gid='+encodeURIComponent(activeGuild)
 root.onsubmit=async e=>{
   e.preventDefault()
   const data=Object.fromEntries(Object.entries(fields).map(([k,f])=>[k,f.value.trim()]))
   if(data.invite&&!inviteHref(data.invite)){status.textContent='Проверьте ссылку Discord.';fields.invite.setAttribute('aria-invalid','true');fields.invite.focus();return}
   fields.invite.removeAttribute('aria-invalid')
   save.disabled=true
   try{
     await api('clan-profile',{op:'save',...data,is_public:visible.checked,recruiting:recruiting.checked})
     root.dispatchEvent(new CustomEvent('revision',{detail:undefined}));status.textContent='Карточка сохранена.'
     if(!toolbar.querySelector('a'))el('a',toolbar,'Открыть карточку','button').href='/clan-profile?gid='+encodeURIComponent(activeGuild)
   }catch(e){status.textContent=e.message}
   finally{save.disabled=false}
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
 b.onclick=async()=>{b.disabled=true;try{await fn()}catch(e){toast(e.message==='409'?'Данные изменились. Откройте раздел заново.':e.message)}finally{b.disabled=false}}
 return b
 }
 function section(label,parent=root){
 const x=el('details',parent,'','fold');el('summary',x,label);return x
 }
 async function save(op,value){
 if(!confirm('Сохранить изменения для этого сервера?'))return
 const next=await api('hub',{op,value,rev:d.rev,safeRev:d.safeRev})
 const state=await api('state')
 if(state.gid!==activeGuild){location.reload();return}
 dashboard(state);toast(next.warning||'Сохранено')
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
 const row=section(n+' · '+key,list)
 row.ontoggle=async()=>{
 if(!row.open||row.children.length>1)return
 try{
 const m=await api('hub',{op:'person',key})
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
 button('Сохранить заметку',()=>save('note',{key,note:note.value}),row)
 const job=select('Специализация',m.jobs.map(n=>[n,n]),row)
 for(const add of [true,false])button(add?'Назначить':'Снять',()=>save('role',{key,job:job.value,add}),row)
 el('p',section('Операции и история ролей',row),[...m.changes,...m.log].join('\n')||'Записей пока нет.')
 }catch(e){toast(e.message)}
 }
 }
 limit+=40
 if(limit<found.length){const next=button('Показать ещё',()=>{next.remove();more()},list)}
 }
 more()
 }
 q.oninput=draw;draw()
 }else if(tab==='recruit'){
 title('Заявки из веб-каталога')
 const webQueue=el('div',root)
 try{
 const rows=await api('clan-applications',{clan_gid:activeGuild})
 if(!rows.length)el('p',webQueue,'Заявок с сайта пока нет.')
 for(const z of rows){const item=el('article',webQueue);el('h3',item,'#'+z.id+' · '+(z.applicant_name||'Кандидат'));el('p',item,z.message);el('small',item,({pending:'Ожидает решения',approved:'Одобрено',rejected:'Отклонено'})[z.status]||z.status);if(z.status==='pending'){const reason=inputField(item,'Комментарий к решению','text',300,false);for(const [status,label] of [['approved','Одобрить'],['rejected','Отклонить']]){const btn=el('button',item,label,status==='approved'?'primary':'');btn.type='button';btn.onclick=async()=>{btn.disabled=true;try{await api('clan-decide',{id:z.id,status,reason:reason.value});await hub(root,tab);toast('Решение сохранено')}catch(e){toast(e.message)}finally{btn.disabled=false}}}}}
 }catch(e){el('p',webQueue,'Не удалось загрузить заявки с сайта: '+e.message)}
 title('Заявки из Discord')
 str('Решений по сотрудникам · '+(Object.entries(d.staff).map(([k,n])=>k+' — '+n).join(', ')||'нет данных'))
 const query=field('Найти кандидата','','search'),stage=select('Этап',[['all','Все'],['new','Новые'],['interview','Собеседование'],['trial','На испытании'],['closed','Закрытые']])
 const cards=[]
 const filter=()=>{for(const [row,z] of cards){
 const key=z.trial*1000>Date.now()?'trial':z.closed?'closed':z.interview?'interview':'new'
 row.hidden=!(stage.value==='all'||stage.value===key)||!(z.name+' '+z.id+' '+z.summary).toLowerCase().includes(query.value.toLowerCase())
 }}
 query.oninput=filter;stage.onchange=filter
 for(const z of d.applications){
 const row=section('#'+z.id+'  '+z.name+' · '+z.signal)
 cards.push([row,z])
 el('p',row,z.summary+'\nЗа · '+z.poll.filter(n=>n===1).length+' / Против · '+z.poll.filter(n=>n===-1).length)
 if(z.trial)el('p',row,'Проверить испытательный срок · '+date(z.trial))
 if(!z.closed){
 const t=field('Время собеседования · местное',z.interview,'datetime-local',row)
 button('Назначить',()=>save('interview',{key:z.id,when:when(t.value)}),row)
 }
 }
 title('Условия приёма')
 str('Возраст и часы задаются в разделе «Клан и набор». Голоса штаба принимаются через /opinion. Итоговое решение — через /review.')
 el('a',root,'Редактировать анкету и условия →','button').href='/panel?section=intake'
 }else if(tab==='schedule'){
 for(const r of d.calendar){
 const row=section(r.name+' · '+date(r.next))
 el('p',row,r.kind+' · '+(r.repeat?'Каждые '+r.repeat+' дн.':'Однократно'))
 button('Убрать из расписания',()=>save('stop',{key:r.id}),row)
 }
 str('Время вводится в вашем часовом поясе. Опубликованные сборы отменяются отдельно через Discord. Для обязательного сбора нужно минимум два часа до старта и тип со штрафом.')
 const name=field('Название'),kind=select('Тип',d.kinds.map(v=>[v,v])),next=field('Дата и время',null,'datetime-local'),duration=field('Минут · 1–720',60,'number'),size=field('Мест · 1–500',25,'number'),repeat=select('Повтор',[[0,'Один раз'],[1,'Каждый день'],[7,'Каждую неделю']]),room=select('Голосовой канал',[['Рейд','Рейд'],['База','База']]),must=field('Обязательная явка',false,'checkbox')
 button('Добавить сбор',()=>save('calendar',{name:name.value,kind:kind.value,next:when(next.value),duration:+duration.value,size:+size.value,repeat:+repeat.value,room:room.value,must:must.checked})).className='primary'
 title('Экстренный сбор')
 config({alarm:['Пауза между тревогами в секундах · 30–3600','number'],repeat:['Повторить тревогу через 1–45 минут · 0 выключает','number']})
 }else if(tab==='reports'){
 if(!d.events.length)str('Сборов пока нет.')
 for(const e of d.events){
 const row=section('#'+e.id+' · '+e.kind+' · '+date(e.start))
 el('p',row,e.name+' · '+(e.cancel?'Отменён':e.closed?'Завершён':'Активен')+'\nЗачтено · '+e.attended+' из '+e.invited+' приглашённых')
 if(!e.closed&&e.people.length){
 const sel=select('Участник',e.people.map(u=>[u.uid,u.name]),row),team=field('Отряд и должность','','text',row)
 button('Назначить',()=>save('team',{key:e.id,user:sel.value,team:team.value}),row)
 }
 for(const u of e.people)el('p',row,[u.name,u.team,u.vote,u.reason,u.response!=null?'Ответ через '+Math.max(0,u.response)+' с':'',u.late!=null?'Вход через '+u.late+' с':'',Math.floor(u.seconds/60)+' мин',u.credited?'Зачёт':''].filter(Boolean).join(' · '))
 }
 }else if(tab==='rust'){
 if(location.pathname!=='/demo'){const wipePanel=el('section',root,'','card');wipeCenter(wipePanel,activeGuild,next=>{v.wipe=next.wipe;d.rev=next.guildRev}).catch(e=>el('p',wipePanel,e.message==='403'?'WIPE CENTER недоступен: проверьте модуль сборов.':'Не удалось загрузить готовность к вайпу.'))}
 for(const m of Object.values(d.monitor)){
 title(m.name)
 str(m.status==='unknown'?'Данные недоступны':m.status+' · '+m.players+'/'+m.max+' · Очередь '+m.queue+' · '+m.map)
 if(m.history?.length){
 const chart=el('div',root,'','chart')
 if(m.history.length)str('Последние '+m.history.length+' замеров · мин. '+Math.min(...m.history)+' / пик '+Math.max(...m.history)+' / среднее '+Math.round(m.history.reduce((a,b)=>a+b,0)/m.history.length))
 for(const n of m.history){const bar=el('button',chart);bar.title=n;bar.type='button';bar.style.height=Math.max(2,98*n/Math.max(1,Number(m.max)||Number(m.last_good?.max)||Math.max(...m.history)))+'%'}
 }
 str('Проверено · '+date(m.time))
 }
 str('Обновление раз в 5 минут. Уведомления о смене статуса, вайпе и свободных местах приходят в «сборы». Команда /rust показывает сводку.')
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
