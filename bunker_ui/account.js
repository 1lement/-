function logout(node){
 el('button',node,'Выйти').onclick=()=>api('logout',{}).then(()=>location.replace('/')).catch(trouble)
}
function developerStats(root,d){
 const c=d.counts||{},w=d.web_metrics||{}
 const grid=el('div',root,'','developer-metrics')
 for(const [label,value] of [
   ['Просмотры · 7 дней',w.views_week],['Просмотры · всего',w.views_total],
   ['OAuth2 · 7 дней',w.oauth_week],['OAuth2 · всего',w.oauth_total],
   ['Серверы · всего',c.total],['Активные',c.active],['Ожидают заявки',c.pending],
   ['Истекли',c.expired],['Участники Discord',c.members],['Кланы в топе',c.clans],
   ['Загружено ботов',d.loaded],['Команды · 7 дней',d.weekly]
 ]){
   const cell=el('div',grid,'','card');el('small',cell,label);el('strong',cell,value??'—')
 }
 if(Object.keys(c.modules||{}).length){
   const details=el('details',root,'','fold')
   el('summary',details,'Модули на загруженных серверах')
   for(const item of Object.values(c.modules)){
     const row=el('div',details,'','row')
     el('b',row,item.label);el('div',row,'Включено · '+item.enabled+'   /   Ограничено тарифом · '+item.blocked)
   }
 }
}
async function profile(gid,data){
 data=data||await api('profile',{gid})
 page('МОЙ ПРОФИЛЬ',data.guild)
 el('a',main,'← Мои серверы','button').href='/servers'
 if(data.player){
   playerProfile12(el('div',main,'','p12'),gid,data)
 }else{
   const dossier=el('section',main,'','card player-dossier');el('small',dossier,'BUNKER / PLAYER');el('h3',dossier,data.name||data.guild);el('p',dossier,(data.roles||[]).join(' · ')||'Участник');el('p',dossier,'BUNKER '+(data.plan||'Basic'))
   const grid=el('div',main,'','grid')
   for(const [k,name] of Object.entries({xp:'Опыт',bp:'BP',scrap:'Скрап',events:'Сборы',raids:'Рейды',sec:'Часы в голосе',contracts:'Контракты'})){
   const card=el('div',grid,'','card')
   el('small',card,name);el('h3',card,k==='sec'?(data.stats[k]/3600).toFixed(1):data.stats[k])
   }
   if(data.progress?.week){
   const p=data.progress
   el('h3',main,'Сезонный пропуск · '+p.tier+'/10')
   const bar=el('progress',main);bar.max=10;bar.value=p.tier
   el('p',main,'За неделю в голосе · '+p.minutes+' / 180 мин')
    const badges=el('div',main,'','badges57')
   for(const [name,goal] of Object.entries({'На связи':'1 час в голосе','Контрактник':'1 контракт','Ветеран':'10 сборов','Штурмовик':'5 рейдов'})){
   const unlocked=p.badges.includes(name)
   const cell=el('div',badges,'','entry57')
   el('small',cell,unlocked?'★ Открыто':'Цель');el('h4',cell,name);el('div',cell,goal)
   }
   }
 }
 const workspace=el('div',main,'','imm-player-grid')
 const panel=(name)=>{const card=el('section',workspace,'','card');el('h3',card,name);return card}
 const calendar=panel('Мои ближайшие сборы');if(!data.upcoming?.length)el('p',calendar,'Нет предстоящих сборов с вашим участием.');for(const r of data.upcoming||[])el('p',calendar,r.name+' · '+new Date(r.start*1000).toLocaleString('ru'))
 const member08=panel('Карточка участника');card08(member08,gid).catch(()=>el('p',member08,'Карточка доступна участникам клана.'))
 const wipePanel=panel('WIPE CENTER');wipeCenter(wipePanel,gid).catch(e=>el('p',wipePanel,e.message==='403'?'Раздел недоступен: проверьте роль и модуль WIPE CENTER.':'Не удалось загрузить готовность к вайпу.'))
 const activity=panel('Моя активность');if(!data.days?.length)el('p',activity,'Нет данных.');for(const [date,msg,sec] of data.days||[])el('p',activity,date+' · '+msg+' сообщ. · '+Math.round(sec/60)+' мин')
 const leave=panel('Отпуск');el('p',leave,data.leave*1000>Date.now()?'До '+new Date(data.leave*1000).toLocaleString('ru'):'Нет активного отпуска.');for(const r of (data.cases||[]).filter(r=>r.kind==='leave'))el('p',leave,(r.days||0)+' дн. · '+r.status)
 const applications=panel('Мои заявки');if(!data.applications?.length&&!data.cases?.some(r=>r.kind==='apply'))el('p',applications,'Нет заявок.');for(const r of data.applications||[])el('p',applications,r.name+' · '+({pending:'На рассмотрении',approved:'Одобрено',rejected:'Отклонено'}[r.status]||r.status));for(const r of (data.cases||[]).filter(r=>r.kind==='apply'))el('p',applications,r.status)
 el('h3',main,'Личные уведомления')
 for(const [key,name,on] of data.prefs){
 const row=el('div',main,'','row');el('strong',row,name)
 const btn=el('button',row,on?'Включены':'Выключены',on?'on':'')
 let enabled=on
 btn.setAttribute('role','switch')
 function paint(){btn.setAttribute('aria-checked',String(enabled));btn.classList.toggle('on',enabled);btn.textContent=enabled?'Включены':'Выключены'}
 paint()
 btn.onclick=()=>Desk.run(btn,async()=>{
   enabled=!enabled;paint()
   try{await api('notify',{key,gid,enabled});toast('Настройки уведомлений сохранены')}
   catch(e){enabled=!enabled;paint();btn.classList.add('rollback');throw e}
 })
 }
}
async function overview(form,key){
 const d=await api('overview',{})
 if(key==='roster'){
 const search=el('input',form);search.placeholder='Имя или Discord ID'
 const list=el('div',form)
 function draw(){
 list.replaceChildren()
 const rows=d.roster.filter(([id,n])=>(n+' '+id).toLowerCase().includes(search.value.toLowerCase()))
 el('small',list,'НАЙДЕНО · '+rows.length)
 let limit=0
 function more(){
 for(const [id,n,bp] of rows.slice(limit,limit+50)){
 const row=el('div',list,'','row'),label=el('div',row)
 el('strong',label,n);el('p',label,id);el('b',row,bp+' BP')
 }
 limit+=50
 if(rows.length>limit){const btn=el('button',list,'Ещё');btn.type='button';btn.onclick=()=>{btn.remove();more()}}
 }
 more()
 }
 search.oninput=draw;draw();return
 }
 const grid=el('div',form,'','grid')
 for(const [name,value] of [['В голосе',d.voice],['Заявки',d.applications],['Тикеты',d.tickets]]){
 const card=el('div',grid,'','card');el('small',card,name);el('h3',card,value)
 }
 el('h3',form,'Активность клана')
 const opts=el('div',form,'','actions'),period=el('select',opts),metric=el('select',opts)
 for(const n of [7,14,30])period.add(new Option(n+' дн.',n))
 metric.add(new Option('Сообщения','1'));metric.add(new Option('Минуты в голосе','2'))
 const chart=el('div',form,'','chart'),detail=el('p',form)
 function draw(){
 chart.replaceChildren()
 const days=d.days.slice(-Number(period.value)),vals=days.map(t=>metric.value==='1'?t[1]:Math.floor(t[2]/60)),max=Math.max(1,...vals)
 detail.textContent='Всего за период · '+vals.reduce((a,b)=>a+b,0)+' / МСК'
 days.forEach(([date],i)=>{
 const btn=el('button',chart);btn.type='button';btn.title=date+' · '+vals[i];btn.setAttribute('aria-label',btn.title)
 btn.style.height=(2+vals[i]/max*96)+'%'
 btn.onclick=btn.onfocus=btn.onmouseenter=()=>detail.textContent=btn.title
 })
 }
 period.onchange=metric.onchange=draw;draw()
}
function statusView(){
 page('МОНИТОРИНГ','Статус сервисов')
 const services=el('section',main,'','services06')
 services.setAttribute('aria-live','polite')
 const rows=['Веб-панель','Discord','Серверы'].map(t=>{const r=el('div',services,'','card');el('b',r,t);return el('strong',r,'Проверяем…')})
 const stamp=el('p',main)
 async function tick(){
 try{
 const d=await api('status')
 rows[0].textContent='Работает';rows[1].textContent=d.online===true?'В сети':d.online===false?'Нет соединения':'Нет данных';rows[2].textContent=d.servers??'—'
 }catch{rows.forEach(x=>x.textContent='Нет данных')}
 for(const row of rows)row.dataset.live=String(['В сети','Работает'].includes(row.textContent))
 stamp.textContent='Последняя проверка · '+new Date().toLocaleTimeString('ru')+' · интервал 30 секунд'
 }
 networkButton(main,'Проверить сейчас',tick)
 tick();setInterval(()=>{if(!document.hidden)tick()},30000)
}
async function updates(){
 page('BUNKER  /  НОВОСТИ','Обновления')
 const intro=el('p',main,'Что появилось, изменилось и стало работать лучше. В Discord эти новости приходят в ШТАБ → «обновления».')
 try{
 const history=await api('updates')
 const filter=el('div',main,'','actions'),feed=el('div',main,'','feed')
 const labels={new:'Новое',changed:'Изменения',fixed:'Исправления'}
 function show(group){
 feed.replaceChildren()
 for(const btn of filter.children)btn.className=btn.dataset.group===group?'primary':''
 for(const [i,entry] of history.entries()){
 if(group&&!entry[group].length)continue
 const row=el('article',feed)
 el('small',row,(i===0?'ПОСЛЕДНИЙ ВЫПУСК  /  ':'')+new Date(entry.date).toLocaleDateString('ru-RU',{year:'numeric',month:'long',day:'numeric',timeZone:'Europe/Moscow'}))
 el('h3',row,entry.title)
 for(const [k,name] of Object.entries(labels)){
 if(!entry[k].length||group&&k!==group)continue
 el('h4',row,name,k)
 const ul=el('ul',row)
 for(const line of entry[k])el('li',ul,line)
 }
 }
 if(!feed.children.length)el('p',feed,'В этой категории пока нет записей.')
 }
 for(const [key,name] of Object.entries({'':'Все',...labels})){
 const b=el('button',filter,name);b.dataset.group=key;b.onclick=()=>show(key)
 }
 show('')
 }catch{intro.textContent='Не удалось загрузить новости. Повторите попытку позже.'}
}
function builder(form,data,done){
 form.className='editor5'
 const controls=el('div',form),screen=el('div',form,'','screen5')
 el('small',screen,'ПРЕДПРОСМОТР DISCORD')
 const by=el('div',screen,'БУНКЕР   ·   БОТ','by5')
 by.prepend(Object.assign(document.createElement('img'),{src:'/ui/brand.svg',width:34,alt:''}))

 el('p',controls,'Создайте объявление для канала Discord. Упоминания не отправят уведомлений.')
 const select=el('select',el('label',controls,'Канал'))
 select.add(new Option('Выберите канал',''))
 for(const [id,title] of data.pools.text||[])if(id!==data.config.channels?.['обновления'])select.add(new Option(title+' · '+id,id))
 select.required=true
 if(select.options.length===1){
   Desk.empty(controls,'Нет доступного канала','Привяжите текстовый канал для публикаций.','Привязки каналов',()=>location.assign('/panel?section=channels'),'Hash')
   screen.remove();select.parentElement.remove();return
 }
 const title=el('input',el('label',controls,'Заголовок'));title.required=true;title.maxLength=120
 const body=el('textarea',el('label',controls,'Сообщение'));body.rows=5;body.maxLength=2000;body.required=true
 const color=el('input',el('label',controls,'Цвет'));color.type='color';color.value='#ff773f'
 const recipes=el('div',controls,'','tools')
 for(const [name,text,tint] of [['Сбор','Время по МСК • …\nГолосовой канал • …\nПодтвердите явку в канале сборов.','#ff8049'],['Вайп','Сервер • …\nВремя старта • …\nТочка встречи • …','#6ac6ff'],['Набор открыт','Требования • …\nОставьте заявку в канале набора.','#61deb2']]){
 action(recipes,name,()=>{
 if((body.value||title.value)&&!confirm('Заменить текущий текст шаблоном?'))return
 title.value=name;body.value=text;color.value=tint;body.dispatchEvent(new Event('input',{bubbles:true}))
 })
 }
 const files=el('details',controls)
 el('summary',files,'Свои шаблоны · JSON')
 const file=field57(files,'Загрузить с устройства','','file');file.accept='.json'
 file.onchange=async()=>{
 try{
 const f=file.files[0];if(!f)return
 if(f.size>60000)throw Error()
 const x=JSON.parse(await f.text())
 const ok=(v,n)=>typeof v==='string'&&v.length<=n
 if(!ok(x.title,120)||!ok(x.body,2000)||!/^#[0-9a-f]{6}$/i.test(x.color)||!Array.isArray(x.fields)||x.fields.length>6||!x.fields.every(v=>ok(v.name,80)&&ok(v.value,400)&&typeof v.inline==='boolean'))throw Error()
 if(!confirm('Заменить содержимое редактора? Канал останется прежним.'))return
 title.value=x.title;body.value=x.body;color.value=x.color
 fields.length=0;rows.replaceChildren();refresh()
 for(const v of x.fields){
 add.click();const r=fields.at(-1);r.name.value=v.name;r.value.value=v.value;r.inline.checked=v.inline
 }
 body.dispatchEvent(new Event('input',{bubbles:true}))
 }catch{toast('Проверьте формат шаблона BUNKER.')}finally{file.value=''}
 }
 action(files,'Скачать шаблон',()=>download57('BUNKER-template.json',JSON.stringify({title:title.value,body:body.value,color:color.value,fields:values()},null,2)))
 const count=el('small',controls)
 const preview=el('div',screen,'','embed')
 const rows=el('div',controls),fields=[]
 const add=action(controls,'＋ Поле',()=>{
 if(fields.length>=6)return
 const row=el('div',rows,'','field5')
 const name=el('input',el('label',row,'Название поля')),value=el('textarea',el('label',row,'Значение')),inline=el('input',el('label',row,'В строке'))
 inline.type='checkbox';name.required=value.required=true;name.maxLength=80;value.maxLength=400
 const field={name,value,inline}
 fields.push(field)
 for(const x of [name,value,inline])x.oninput=refresh
 action(row,'Удалить поле',()=>{fields.splice(fields.indexOf(field),1);row.remove();refresh();form.dispatchEvent(new Event('input'))})
 refresh();name.focus();form.dispatchEvent(new Event('input'))
 })
 function values(){return fields.map(f=>({name:f.name.value,value:f.value.value,inline:f.inline.checked}))}

 function refresh(){count.textContent=body.value.length+' / 2000';preview.replaceChildren();preview.style.borderColor=color.value;el('b',preview,title.value||'Заголовок');el('p',preview,body.value||'Текст объявления')
 add.disabled=fields.length>=6
 const group=el('div',preview,'','inline5')
 for(const field of values()){
 const block=el('div',group,'',field.inline?'':'full5')
 el('b',block,field.name||'Поле');el('p',block,field.value||'Значение')
 }
 }
 for(const field of [title,body,color])field.oninput=refresh
 refresh()
 const button=el('button',controls,'Опубликовать','primary'),status=el('p',controls)
 Desk.draft(form,()=>form.requestSubmit(button),()=>{form.replaceChildren();done();builder(form,data,done)},'Опубликовать')
 form.onsubmit=async e=>{
 e.preventDefault()
 if(button.disabled||!Desk.valid(form))return
 if(!confirm('Опубликовать в «'+select.selectedOptions[0].text+'» на сервере «'+data.guild+'»?'))return
 button.disabled=true
 try{
 await api('announce',{channel:select.value,title:title.value,body:body.value,color:color.value,fields:values()})
 done();form.dispatchEvent(new Event('clean'));status.textContent='Объявление опубликовано.';toast(status.textContent)
 }catch(err){Desk.failure(err,()=>button.click());status.textContent=err.message==='409'?'Подождите 10 секунд и проверьте выбранный сервер.':Desk.message(err)}
 finally{button.disabled=false}
 }
}
