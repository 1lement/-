// The draft lives in the dashboard closure, scoped to one server and revision.
function actionError(e){
 return ({401:'Войдите заново',403:'Недостаточно прав',409:'Настройки изменились. Обновите страницу.',429:'Слишком много запросов. Повторите позже.',503:'Бот временно недоступен',500:'Ошибка сервера'})[e.message]||e.message
}
function pane(root,title,help){
 const box=el('section',root,'','setting-box')
 el('h4',box,title)
 if(help)el('p',box,help,'explain')
 return box
}
function toggleControl(root,title,value,change){
 const row=el('label',root,'','toggle-line')
 el('b',row,title)
 const input=el('input',row);input.type='checkbox';input.setAttribute('role','switch')
 input.checked=!!value;input.onchange=()=>change(input.checked)
 return input
}
function editField(root,title,value,kind,change,options={}){
 const label=el('label',root,title,'edit-field')
 const input=el(kind==='area'?'textarea':kind==='select'?'select':'input',label)
 if(kind==='select'){
   for(const [id,name] of options.items)input.add(new Option(name,id))
 }else if(kind!=='area')input.type=kind
 Object.assign(input,Object.fromEntries(Object.entries(options).filter(([k])=>k!=='items')))
 input.value=value??''
 input.oninput=()=>change(kind==='number'?input.valueAsNumber:input.value)
 return input
}
function findBox(root,text,filter){
 const input=el('input',root,'','find-box');input.type='search';input.placeholder=text;input.setAttribute('aria-label',text)
 input.oninput=()=>filter(input.value.toLowerCase().trim());return input
}
function moduleCards(root,data,d,draw,update,prefs){
 const specs={
 welcome:['MessageSquare','Встречайте новичков и отправляйте прощания.','greetings','Приветствия'],
 voice:['Headphones','Личные голосовые каналы и управление доступом.','rooms','Приватные комнаты'],
 events:['Radio','Тревоги, сборы клана и награды за явку.','rates','Сборы и рейды'],
 tickets:['Ticket','Обращения, шаблоны и сроки ответа.','support','Поддержка'],
 guests:['Users','Гостевой вход и доступ кандидатов.','roles','Гостевой вход'],
 core:['Activity','Помощник для участников в Discord.','channels','ИИ CORE'],
 cups:['Trophy','Турнирная сетка и новые соревнования.','channels','Турниры'],
 music:['Headphones','Воспроизведение в голосовом канале.','channels','Музыка'],
 heal9:['Shield','Восстановление объектов и связей сервера.','cats','Восстановление']
 }
 const filters=el('div',root,'','module-filters')
 let state='Все',q=''
 findBox(filters,'Поиск модулей',s=>{q=s;render()})
 const switches=el('div',filters,'','segments')
 for(const title of ['Все','Включены','Выключены','Избранное']){
   const b=action(switches,title,()=>{state=title;render()})
   b.dataset.filter=title
 }
 const grid=el('div',root,'','module-grid')
 prefs.favoriteModules??=[]
 function render(){
   grid.replaceChildren()
   for(const b of switches.children)b.setAttribute('aria-pressed',String(state===b.dataset.filter))
   for(const [id,name] of data.modules){
     const [icon,description,to,title]=specs[id]||['Settings',name,'roles',name]
     const on=d.modules[id],tariffLocked=data.blocked?.includes(id),installLocked=data.installation_locked?.includes(id),locked=tariffLocked||installLocked,star=prefs.favoriteModules.includes(id)
     if(![name,title,description].join(' ').toLowerCase().includes(q)||state==='Включены'&&!on||state==='Выключены'&&on||state==='Избранное'&&!star)continue
     const card=el('section',grid,'','module-card')
     card.classList.toggle('enabled',on)
     const top=el('div',card,'','module-top')
     top.innerHTML=symbol(icon)
     const mark=action(top,star?'★':'☆',()=>{
       prefs.favoriteModules=star?prefs.favoriteModules.filter(x=>x!==id):[...prefs.favoriteModules,id];prefs.persist();render()
     },'mini-star')
     mark.setAttribute('aria-label','Избранное · '+title);mark.setAttribute('aria-pressed',String(star))
     const toggle=toggleControl(top,title,on,n=>{
       d.modules[id]=n;card.classList.toggle('enabled',n);status.textContent=n?'Включён':'Выключен';update()
       if(state==='Включены'||state==='Выключены')render()
     })
     toggle.disabled=locked
     el('h4',card,title);el('p',card,description)
     const bottom=el('div',card,'','module-bottom')
     const status=el('small',bottom,tariffLocked?'Ограничен тарифом':installLocked?'Не установлен · /setup':on?'Включён':'Выключен')
     action(bottom,['channels','roles','cats'].includes(to)?'Привязки ↗':'Настроить →',()=>draw(to),'jump')
   }
   if(!grid.children.length)el('p',grid,'Нет модулей по этому фильтру.')
 }
 render()
}
function wizard04(form,data,draw){
 form.classList.add('wizard06')
 const w=data.wizard,boxes={},note=t=>el('p',form,t)
 el('h4',form,data.guild+' • '+data.plan)
 note('Поднимите роль бота выше управляемых ролей. Техадминистратор '+(w.tech?'привязан':'не назначен')+'.')
 note('Привяжите существующие роли и каналы. Перед созданием недостающих каналов проверьте план установки.')
 const links=el('div',form,'','actions')
 for(const [key,title] of Object.entries({diagnostics:'Диагностика',roles:'Роли',cats:'Категории',channels:'Каналы',matrix:'Полномочия'}))action(links,title,()=>draw(key))
 if(w.report)note(w.report)
 if(w.pending)note('Операция прервана. Проверьте выбранные параметры и повторите предпросмотр.')
 if(w.wait)note('До следующего изменения состава модулей при открытии страницы оставалось '+w.wait+' с.')
 el('h4',form,'Шаблон и модули')
 const preset=el('select',form),templates={'Пользовательский':w.pending?.selected||w.selected,'Минимальный':[],'Небольшой клан':['clan','events','social'],'Большой клан':['clan','events','social','tickets','voice','progress','security','moderation','welcome','guests'],'Киберспортивный':['events','progress','social','voice','cups','moderation']}
 preset.setAttribute('aria-label','Шаблон установки')
 for(const name of Object.keys(templates))el('option',preset,name)
 const grid=el('div',form,'','grid module-grid06')
 for(const [key,title] of Object.entries(w.labels)){
   const row=el('label',grid),box=boxes[key]=el('input',row)
   box.type='checkbox';box.disabled=key==='hq'||!w.available.includes(key)
   box.onchange=()=>{preset.selectedIndex=0;invalidate()}
   el('span',row,title+(w.available.includes(key)?'':' • недоступно'))
 }
 const selected=()=>Object.keys(boxes).filter(k=>boxes[k].checked)
 function invalidate(){result.replaceChildren();form.dispatchEvent(new Event('draft'))}
 function choose(keys){
   for(const [key,box] of Object.entries(boxes))box.checked=key==='hq'||!box.disabled&&keys.includes(key)
 }
 choose(templates['Пользовательский'])
 preset.onchange=()=>{invalidate();choose(templates[preset.value])}
 action(form,'Экспорт шаблона',()=>download57('BUNKER-modules.json',JSON.stringify({version:4,selected:selected()},null,2)))
 note('Импортируются только разделы. ID сервера и ролей не переносятся. Проверьте местные привязки.')
 const file=el('input',form);file.type='file';file.accept='.json'
 file.onchange=async()=>{
   invalidate()
   try{
     if(!file.files[0]||file.files[0].size>8192)throw Error()
     const doc=JSON.parse(await file.files[0].text())
     if(doc.version!==4||!Array.isArray(doc.selected)||!doc.selected.every(k=>w.available.includes(k)))throw Error()
     preset.selectedIndex=0;choose(doc.selected)
   }catch{el('p',result,'Проверьте файл шаблона и доступность модулей по тарифу.','warn')}
 }
 action(form,'Предпросмотр установки',()=>review('install'),'primary')
 const tools=el('details',form);el('summary',tools,'Сброс и удаление структуры')
 el('p',tools,'Перед применением создаётся резервная копия. Удаление каналов уничтожит их переписку. Восстановить её из копии нельзя.')
 tools.hidden=!!data.demo
 const target=el('select',tools)
 for(const [k,v] of Object.entries(w.labels))if(k!=='hq')el('option',target,v).value=k
 target.onchange=invalidate
 for(const [k,v] of Object.entries({module:'Сброс параметров раздела',remove:'Удаление структуры отключённого раздела',settings:'Сброс общих настроек',stats:'Новый период статистики',panels:'Обновление панелей'}))action(tools,v,()=>review(k))
 const result=el('div',form);result.setAttribute('aria-live','polite')
 async function review(kind){
   result.replaceChildren();const out=el('div',result)
   try{
     const plan=await api('installation',{op:'preview',kind,target:target.value,selected:selected(),rev:data.rev})
     el('h4',out,'Проверьте изменения')
     for(const line of plan.lines)el('p',out,line)
     action(out,'Подтвердить и применить',async()=>{
       if(kind==='remove'&&!confirm('Удалить перечисленные каналы вместе с перепиской?'))return
       const lock=Array.from(form.querySelectorAll('input,button,select')).filter(x=>!x.disabled)
       lock.forEach(x=>x.disabled=true)
       try{
         const done=await api('installation',{op:'apply',token:plan.token})
         form.dispatchEvent(new Event('clean'))
         out.replaceChildren();el('p',out,done.report)
         if(form.isConnected)dashboard(await api('state'))
       }catch(e){out.replaceChildren();el('p',out,e.message+' Обновите страницу для проверки результата.','warn')}
       finally{lock.forEach(x=>x.disabled=false)}
     },'primary')
   }catch(e){el('p',out,e.message,'warn')}
 }
}
function settingsPage(form,key,data,d,draw,update,prefs){
 form.className='controls'
 const group=(title,tip)=>pane(form,title,tip)
 const grid=box=>el('div',box,'','setting-grid')
 const change=(obj,k)=>v=>{obj[k]=v;update()}
 const num=(parent,obj,k,title,min,max)=>editField(parent,title,obj[k],'number',change(obj,k),{required:true,min,max,step:1})
 const flag=(parent,obj,k,title)=>toggleControl(parent,title,obj[k],change(obj,k))
 const str=(parent,obj,k,title,max,area=false)=>editField(parent,title,obj[k],area?'area':'text',change(obj,k),{maxLength:max,required:!area})
 const link=(box,k,title)=>action(box,title+' →',()=>draw(k),'jump')
 const plus=d.plus
 if(key==='modules')return moduleCards(form,data,d,draw,update,prefs)
 if(key==='setup'){
   const guide=group('Безопасная установка Discord','Выполните /setup на сервере от имени владельца. Полная установка, подключение существующих объектов и выбор функций не удаляют ваши каналы или роли.')
   if(data.installation?.web_first)el('p',guide,'Безопасная первичная установка включена. BUNKER не создаёт роли клана и не угадывает привязки. Выберите существующие роли и каналы вручную, затем включайте модули по одному.')
   else if(data.installation?.safe)el('p',guide,'Защищённый режим включён · для добавления и отключения разделов откройте /setup.')
   const box=group('Выберите профиль сервера','Шаблон меняет только доступные модули. Перед сохранением можно изменить любой переключатель.')
   const presets=[['Rust Clan','Все инструменты клана',Object.keys(d.modules)],['Community','Общение, гости, поддержка и музыка',['welcome','tickets','voice','music','guests','heal9']],['Small Team','Только комнаты, сборы и приветствия',['voice','events','welcome']],['Competitive','Сборы, турниры, поддержка и приваты',['voice','events','cups','tickets','heal9']]]
   const cards=grid(box)
   for(const [title,help,ids] of presets){
     const b=action(cards,'',()=>{
       for(const id in d.modules)if(!data.blocked?.includes(id)&&!data.installation_locked?.includes(id))d.modules[id]=ids.includes(id)
       update();draw('modules')
     },'preset')
     el('b',b,title);el('p',b,help)
   }
   const next=group('Настроить вручную')
   for(const [id,t] of [['modules','Модули'],['roles','Роли'],['channels','Каналы'],['greetings','Приветствия'],['intake','Анкета'],['moderation','Модерация']])link(next,id,t)
   return
 }
 if(key==='roles'&&d.bindings){
   const page=group('Роли Discord','Подойдёт любая привязанная роль. Бот выдаёт только основную. Без основной роли автоматическая выдача отключена.')
   const pool=new Map(data.pools.recognition)
   for(const warning of data.access_warnings||[])el('p',page,warning,'warn')
   const label=id=>(pool.get(id)||'Роль удалена или недоступна')+' · '+id
   const names=Object.keys(d.bindings)
   const select=editField(page,'Роль BUNKER',names[0],'select',render,{items:names.map(k=>[k,roleDisplayNames[k]||k])})
   const body=el('div',page)
   function render(){
     body.replaceChildren()
     const k=select.value,row=d.bindings[k]
     const selected=[row.primary,...row.extra].filter(Boolean)
     if(data.role_attention?.includes(k))el('p',body,'Одна из ролей удалена. Проверьте привязки и основную роль.','warn')
     if(k==='Тех. администратор')el('p',body,'Каждая из этих ролей даёт полное управление BUNKER на этом сервере.','warn')
     const used=new Set(Object.entries(d.bindings).filter(([n])=>n!==k).flatMap(([,v])=>[v.primary,...v.extra]))
     function mark(primary,extra){
       row.primary=primary
       row.extra=extra.filter(v=>v!==primary)
       update();render()
     }
     const opts=data.pools.roles.filter(([id])=>!used.has(id)).map(([id])=>[id,label(id)])
     if(row.primary&&!opts.some(([id])=>id===row.primary))opts.unshift([row.primary,label(row.primary)])
     editField(body,'Основная роль для выдачи',row.primary,'select',id=>mark(id,row.extra),{items:[['','Не выдавать автоматически'],...opts]})
     el('p',body,'Распознаются · '+selected.length)
     for(const id of selected){
       const line=el('div',body,'','toggle-line')
       el('span',line,label(id)+(id===row.primary?' · основная':''))
       action(line,'Отвязать',()=>mark(id===row.primary?'':row.primary,row.extra.filter(v=>v!==id)))
     }
     if(k==='Гость')return
     findBox(body,'Поиск роли Discord по имени или ID',list)
     const results=el('div',body)
     function list(q){
       results.replaceChildren()
       const choices=[...pool.keys()].filter(id=>!used.has(id)&&!selected.includes(id)&&label(id).toLowerCase().includes(q))
       for(const id of choices.slice(0,12))action(results,'+ '+label(id),()=>mark(row.primary,[...row.extra,id]))
       if(!choices.length)el('p',results,'Нет доступных ролей.')
       if(choices.length>12)el('p',results,'Показано 12 из '+choices.length+'. Уточните поиск.')
     }
     list('')
   }
   render()
   return
 }
 if(key==='matrix'&&d.matrix){
   const box=group('Полномочия по действиям','Владелец и тех. администратор сохраняют доступ. Тариф, отключённые модули, ограничения модерации и права Discord остаются в силе.')
   const names=Object.keys(d.bindings).filter(k=>k!=='Тех. администратор')
   const title=k=>roleDisplayNames[k]||k
   const labels={alarm:'Антирейд дома',create:'Создать сбор',formats:'Выбор сбора',newcup:'Создать турнир',cups:'Турниры',play:'Музыка',ai:'CORE',review:'Заявки',support:'Поддержка',vault9:'Сейф',journal:'Журнал',activity:'Активность',settings:'Настройки',refresh:'Обновить панели',setup:'Установка',backup:'Резервная копия',wipe:'Сброс',diag:'Диагностика',guest:'Гости',me:'Профиль',apply:'Заявка в клан',comms_lock:'Радиодисциплина',attendance:'Явка',moderation:'Модерация',warn:'Предупреждение',mute:'Мут',stop:'Завершить сбор',evarchive:'Архив сборов',leave:'Отпуск',vote:'Голосование',guests:'Управление гостями'}
   Object.assign(labels,{'web.map':'Веб · карта','web.analytics':'Веб · аналитика','web.leave':'Веб · отпуска','web.interviews':'Веб · собеседования','web.people':'Веб · участники'})
   const ids=Object.keys(data.actions)
   const label=k=>labels[k]?labels[k]+' · '+k:k
   const hint=k=>k.startsWith('web.')?'По настройкам доступа к панели':['Общие правила','Участники','Штаб','Руководство'][data.actions[k]]
   const filter=findBox(box,'Найти действие',()=>render())
   const source=editField(box,'Скопировать правила действия',ids[0],'select',()=>{},{items:ids.map(k=>[k,label(k)])})
   const target=editField(box,'В действие',ids[1],'select',()=>{},{items:ids.map(k=>[k,label(k)])})
   function changeMatrix(){update();render()}
   action(box,'Скопировать в черновик',()=>{
     if(Object.hasOwn(d.matrix,source.value))d.matrix[target.value]=[...d.matrix[source.value]]
     else delete d.matrix[target.value]
     changeMatrix()
   })
   action(box,'Сбросить все правила',()=>{if(confirm('Вернуть стандартные права в черновике?')){d.matrix={};changeMatrix()}})
   const preview=el('div',box)
   const log=el('details',box)
   el('summary',log,'Последние изменения доступа')
   for(const item of [...(data.permission_history||[])].reverse()){
     el('p',log,new Date(item.ts*1000).toLocaleString('ru-RU')+' · '+item.actor)
     for(const [field,rows] of Object.entries(item.changes)){
       for(const [key,[before,after]] of Object.entries(rows)){
         const value=x=>x==null?'стандарт':Array.isArray(x)?x.map(title).join(', ')||'—':String(x)
         el('p',log,(field==='action_roles'?label(key):title(key))+' · '+value(before)+' → '+value(after))
       }
     }
   }
   const list=el('div',box)
   function render(){
     list.replaceChildren()
     const changed=ids.filter(k=>JSON.stringify(d.matrix[k])!==JSON.stringify(data.config.matrix[k]))
     preview.textContent=changed.length?'Предпросмотр · '+changed.map(k=>label(k)+' → '+(d.matrix[k]?(d.matrix[k].map(title).join(', ')||'только администраторы'):'по умолчанию')).join(' / '):'Изменений нет'
     for(const k of ids.filter(k=>label(k).toLowerCase().includes(filter.value.toLowerCase()))){
       const row=el('details',list,'','setting-box')
       const custom=Object.hasOwn(d.matrix,k)
       el('summary',row,label(k)+' · '+(custom?(d.matrix[k].map(title).join(', ')||'Только администраторы'):hint(k)))
       if(data.actions[k]===3)el('p',row,'Для этого действия сохраняется требование уровня руководства.')
       action(row,custom?'По умолчанию':'Выбрать роли',()=>{
         if(custom)delete d.matrix[k];else d.matrix[k]=[]
         changeMatrix()
         const next=[...list.children].find(n=>n.dataset.action===k);if(next)next.open=true
       })
       row.dataset.action=k
       if(custom)for(const n of names)toggleControl(row,title(n),d.matrix[k].includes(n),on=>{
         d.matrix[k]=on?[...d.matrix[k],n]:d.matrix[k].filter(v=>v!==n)
         changeMatrix()
         const next=[...list.children].find(v=>v.dataset.action===k);if(next)next.open=true
       })
     }
   }
   render();return
 }
 if(['channels','roles','cats'].includes(key)){
   const box=group('Ручные привязки Discord','Выберите существующие объекты Discord для каждой функции. BUNKER не создаёт роли автоматически. Для одной роли или канала доступно одно назначение.')
   const rows=[]
   const query=findBox(box,'Найти назначение, название или ID',q=>{
     for(const [row,k,sel] of rows)row.hidden=!(k+' '+sel.selectedOptions[0]?.text).toLowerCase().includes(q)
   })
   const list=grid(box)
   for(const [k,id] of Object.entries(d[key]||{})){
     const pool=data.pools[data.choices[key][k]]||[]
     const options=pool.map(([id,n])=>[id,n+' · '+id])
     if(!options.some(([n])=>n===id))options.unshift([id,id?'Недоступно · '+id:'Не назначено'])
     const sel=editField(list,roleDisplayNames[k]||k,id,'select',change(d[key],k),{items:options})
     rows.push([sel.parentNode,k,sel])
   }
   if(!rows.length){query.remove();el('p',box,'Завершите /setup в Discord.')}
   return
 }
 if(key==='voice'){
   if(!d.voice)return el('p',form,'Завершите /setup в Discord.')
   const box=group('Начисления за голос','Засчитываются полные интервалы по 10 минут. Лимит действует на одного игрока в сутки.')
   const fields=grid(box)
   num(fields,d.voice,0,'BP за интервал',0,100);num(fields,d.xp,'voice','XP за интервал',0,1000)
   num(fields,d.voice,1,'Лимит часов в сутки',1,24);num(fields,d.voice,2,'Минимум участников',2,10)
   const result=el('output',box,'','estimate')
   const calc=()=>{result.textContent='За час   ·   '+(d.voice[0]||0)*6+' BP   /   '+(d.xp.voice||0)*6+' XP'}
   form.oninput=calc;calc();link(box,'rooms','Приватные комнаты')
 }
 if(key==='xp'){
   const box=group('Опыт за сообщения','Учитываются уникальные сообщения в канале общения. Дневной лимит 0 отключает начисления за сообщения.')
   const fields=grid(box)
   num(fields,d.xp,'message','XP за сообщение',0,100);num(fields,d.xp,'cooldown','Пауза, секунд',10,3600)
   num(fields,d.xp,'daily','Сообщений в сутки',0,1000);num(fields,d.xp,'voice','XP за 10 минут голоса',0,1000)
   const rewards=group('Скрап за уровни','Обычная награда умножается на номер уровня. Для 5 и 15 уровней используется фиксированная сумма.')
   const prizes=grid(rewards)
   num(prizes,d.xp,'level','Скрап × уровень',0,500)
   num(prizes,d.xp,'five','За 5-й уровень',0,5000)
   num(prizes,d.xp,'fifteen','За 15-й уровень',0,5000)
   const season=group('Сезон')
   flag(season,plus,'reset','Сбрасывать сезонную статистику и BP')
   link(season,'rates','Награды за сборы')
 }
 if(key==='rates'){
   const box=group('Правила начисления','Изменения действуют для новых сборов. Нулевой штраф за отказ отключает обязательную явку для данного типа.')
   num(box,plus,'bonus','Множитель базовой награды, %',0,300)
   for(const [name,row] of Object.entries(d.rates)){
     const fold=el('details',box,'','rate-fold')
     el('summary',fold,name);const fields=grid(fold)
     ;['Готов, BP','Возможно, BP','Штраф за отказ, BP','База за явку, BP','Штраф без ответа, BP','Штраф за неявку, BP','Опыт за явку, XP'].forEach((label,i)=>{
       if(name==='Антирейд'&&i===1)return
       num(fields,row,i,label,0,5000)
     })
   }
 }
 if(key==='rooms'){
   const box=group('Новая комната','Действует для новых приватных комнат клана. Вместо {user} бот подставит имя владельца.')
   str(box,d.rooms,'name','Шаблон названия',64)
   const row=grid(box);num(row,d.rooms,'limit','Мест · 0 без лимита',0,99);num(row,d.rooms,'bitrate','Битрейт, кбит/с',8,data.bitrate)
   flag(box,d.rooms,'locked','Закрывать вход для состава');flag(box,d.rooms,'video','Разрешать видео и трансляции')
   link(box,'cats','Категория приватов')
 }
 if(key==='clan'){
   const box=group('Профиль набора','Статус набора общий для Discord и каталога. Текст панели и требования к Discord-анкете меняются здесь.')
   const row=grid(box)
   str(row,d.clan,'name','Название',60);str(row,d.clan,'tag','Тег',12)
   num(row,d.clan,'age','Возраст',13,99);num(row,d.clan,'hours','Минимум часов в Rust',0,200000)
   str(box,d.clan,'note','Условия и расписание вайпов',100,true)
   flag(box,d.clan,'recruiting','Набор открыт — разрешить новые заявки')
   str(box,d.clan,'title','Заголовок открытой панели',60)
   str(box,d.clan,'text','Дополнительный текст при открытом наборе',250,true)
   str(box,d.clan,'apply_label','Название кнопки подачи заявки',60)
   str(box,d.clan,'closed_title','Заголовок закрытой панели',60)
   str(box,d.clan,'closed_text','Сообщение при закрытом наборе',250,true)
   const sample=el('article',box,'','recruit-preview');el('small',sample,'ПРЕДПРОСМОТР DISCORD');const h=el('h3',sample),status=el('p',sample),body=el('p',sample),button=el('button',sample,'','primary');button.type='button';button.disabled=true
   const img=el('img',sample);img.alt='Пример анимации набора';img.loading='lazy'
   function preview(){const c=d.clan;h.textContent=(c.recruiting?c.title:c.closed_title)||'Вступить в клан';status.textContent=(c.recruiting?'🟢 НАБОР ОТКРЫТ':'🔴 НАБОР ЗАКРЫТ')+' · '+c.tag+' '+c.name;body.textContent=c.recruiting?`${c.age}+ · ${c.hours} ч\n${c.note}\n${c.text}`:c.closed_text;button.textContent=c.recruiting?c.apply_label:'Набор закрыт';const src='/ui/recruit-'+(c.recruiting?'open':'closed')+'.gif';if(img.getAttribute('src')!==src)img.src=src}
   box.addEventListener('input',preview);box.addEventListener('change',preview);preview()
   if(plus)flag(box,plus,'minimum','Проверять минимальный возраст в анкете')
   link(box,'intake','Настроить анкету')
 }
 if(key==='intake'){
   const box=group('Вопросы в Discord','Первые два поля нужны для проверки возраста и Steam. Добавьте до трёх своих вопросов.')
   el('p',box,'1. Ник и возраст   ·   2. Steam или часы в Rust')
   const list=el('div',box),questions=d.questions
   function render(){
     list.replaceChildren()
     function move(from,to){
       const [item]=questions.splice(from,1);questions.splice(to,0,item);render();update()
     }
     questions.forEach((question,i)=>{
       const line=el('div',list,'','entry57')
       const pair=grid(line)
       str(pair,question,'title','Вопрос '+(i+3),40)
       editField(pair,'Тип ответа',question.kind,'select',change(question,'kind'),{items:[['text','Короткий ответ'],['long','Развёрнутый ответ'],['number','Целое число'],['url','Ссылка']]})
       flag(line,question,'required','Обязательный')
       const buttons=el('div',line,'','segments')
       action(buttons,'↑ Выше',()=>move(i,i-1)).disabled=!i
       action(buttons,'↓ Ниже',()=>move(i,i+1)).disabled=i===questions.length-1
       action(buttons,'Удалить',()=>{questions.splice(i,1);render();update()}).disabled=questions.length===1
       line.draggable=true
       line.ondragstart=e=>e.dataTransfer.setData('application/x-bunker-question',String(i))
       line.ondragover=e=>e.preventDefault()
       line.ondrop=e=>{e.preventDefault();const n=e.dataTransfer.getData('application/x-bunker-question');if(n&&questions[n])move(+n,i)}
     })
     if(questions.length<3)action(list,'＋ Добавить вопрос',()=>{questions.push({title:'',kind:'text',required:true});render();update()})
   }
   render()
   const rules=group('Отбор кандидатов')
   flag(rules,plus,'minimum','Проверять возраст по условиям клана');flag(rules,plus,'blockvac','Требовать Steam без VAC и игровых банов')
   const row=grid(rules)
   num(row,plus,'cooldown','Пауза после отказа, ч',0,720);num(row,plus,'trial','Испытательный срок, дней',0,90)
   link(rules,'clan','Возраст и часы в Rust')
 }
 if(key==='alerts'){
   const squad=grid(group('Лимиты отряда','Количество мест по специализациям для новых сборов.'))
   for(const [k,t] of Object.entries({rocket:'Ракетчики',cover:'Прикрытие',build:'Строители',loot:'Лутеры'}))num(squad,d.squad,k,t,0,100)
   const box=group('Экстренные сборы')
   const row=grid(box)
   num(row,plus,'alarm','Между тревогами, с',30,3600);num(row,plus,'repeat','Повтор, мин · 0 отключает',0,45)
   const rust=group('BattleMetrics','До четырёх числовых ID через пробел. Время вайпа указывается в вашем часовом поясе.')
   editField(rust,'Серверы',plus.servers,'text',change(plus,'servers'),{pattern:'[0-9 ]*',maxLength:90})
   const date=new Date(plus.wipe*1000)
   editField(rust,'Ближайший вайп',plus.wipe?new Date(+date-date.getTimezoneOffset()*60000).toISOString().slice(0,16):'','datetime-local',v=>change(plus,'wipe')(v?Date.parse(v)/1000:0))
 }
 if(key==='theme'){
   const box=group('Оформление Discord')
   str(box,plus,'title','Заголовок штаба',40)
   editField(box,'Цвет карточки Rust',plus.color,'color',change(plus,'color'))
   str(box,plus,'rules','Текст над панелью устава',900,true)
   flag(box,plus,'gif','GIF на постоянных панелях и сборах')
   link(box,'greetings','Приветствия и прощания')
 }
 if(key==='greetings'){
   const split=el('div',form,'','compose')
   const box=pane(split,'Сообщения','Пустое поле возвращает стандартный текст.')
   const options=[['','По умолчанию · консоль'],...(data.pools.text||[]).map(([id,t])=>[id,'# '+t])]
   if(!options.some(([id])=>id===d.greetings.channel))options.push([d.greetings.channel,'Недоступный канал · '+d.greetings.channel])
   editField(box,'Канал',d.greetings.channel,'select',change(d.greetings,'channel'),{items:options})
   const hello=str(box,plus,'welcome','При входе',900,true)
   const bye=str(box,plus,'farewell','При выходе',900,true)
   const tokens=el('div',box,'','segments')
   let target=hello
   for(const input of [hello,bye])input.onfocus=()=>target=input
   for(const token of ['{user}','{server}','{memberCount}'])action(tokens,token,()=>{
     target.setRangeText(token,target.selectionStart,target.selectionEnd,'end');target.focus();target.dispatchEvent(new Event('input',{bubbles:true}))
   })
   const preview=pane(split,'Предпросмотр текста');preview.classList.add('sample')
   function show(){
     preview.querySelectorAll('section').forEach(x=>x.remove())
     for(const [label,value] of [['Вход',plus.welcome||'{user}, добро пожаловать в БУНКЕР!'],['Выход',plus.farewell||'До встречи, {user}! Спасибо за время вместе.']]){
       const msg=el('section',preview,'','preview-message')
       el('small',msg,label);el('b',msg,'BUNKER')
       el('p',msg,value.replaceAll('{user}','@Игрок').replaceAll('{mention}','@Игрок').replaceAll('{server}',data.guild).replaceAll('{memberCount}',String(data.members)))
     }
   }
   show();form.oninput=show
   const opts=group('Доставка','Личные уведомления учитывают предпочтения участника.')
   for(const [k,title] of [['join','Приветствовать при входе'],['leave','Прощаться при выходе']])flag(opts,d.logging,k,title)
   for(const [k,title] of [['dm','Дублировать уведомление в ЛС'],['picture','Показывать GIF-карточку'],['links','Добавлять кнопки навигации']])flag(opts,d.greetings,k,title)
   const row=grid(opts);num(row,d.greetings,'delay','Задержка, с',0,60);num(row,d.greetings,'delete','Удалить через, с · 0 оставить',0,86400)
 }
 if(key==='moderation'){
   const box=group('Фильтр сообщений','Проверяет общение, медиа и гостевой чат. Сотрудники штаба исключены.')
   flag(box,d.moderation,'filter','Удалять сообщения с нарушениями')
   flag(box,d.guard,'invites','Блокировать приглашения Discord')
   const row=grid(box)
   for(const [k,title,lo,hi] of [['window','Интервал проверки, с',1,60],['burst','Удалять начиная с сообщения №',2,100],['duplicates','Одинаковых сообщений до срабатывания',2,30],['mentions','Допустимо упоминаний',0,100],['caps','Порог капса, % · 0 выключает',0,100]])num(row,d.guard,k,title,lo,hi)
   editField(box,'Запрещённые фразы · по одной на строку',d.moderation.words.join('\n'),'area',v=>change(d.moderation,'words')(v.split('\n').map(s=>s.trim()).filter(Boolean)),{rows:4})
   editField(box,'Блокировать домены и поддомены · по одному на строку',d.exceptions.domains.join('\n'),'area',v=>change(d.exceptions,'domains')(v.toLowerCase().split('\n').map(s=>s.trim()).filter(Boolean)),{placeholder:'example.org'})
   const except=group('Исключения','Фильтр пропустит сообщения с выбранными ролями или в выбранных каналах.')
   for(const [k,t] of [['roles','Роли'],['text','Текстовые каналы']]){
     const fold=el('details',except,'','rate-fold')
     el('summary',fold,t)
     const fields=grid(fold)
     const pool=(data.pools[k]||[]).filter(([id])=>k!=='text'||['общение','медиа','гостевое-общение'].some(n=>d.channels[n]===id))
     for(const [id,title] of pool)toggleControl(fields,title,d.exceptions[k].includes(id),on=>{
       d.exceptions[k]=on?[...d.exceptions[k],id]:d.exceptions[k].filter(n=>n!==id);update()
     })
     if(!pool.length)el('p',fold,'Нет доступных объектов.')
   }
   const penalty=group('Автомут','После нескольких удалений за 10 минут. Боту нужно право на временное ограничение участников.')
   flag(penalty,d.moderation,'ladder','Ограничивать нарушителей')
   const limits=grid(penalty);num(limits,d.guard,'strikes','Количество нарушений',2,20);num(limits,d.guard,'timeout','Длительность, мин',1,1440)
 }
 if(key==='rights'){
   const box=group('Минимальные должности','Уровень 5 — самый строгий порог. Недоступные уровни исключены для каждого действия.')
   const fields=grid(box)
   for(const [k,v] of Object.entries(d.rights))editField(fields,data.labels[k]||k,v,'select',n=>change(d.rights,k)(+n),{items:[1,2,3,4,5].filter(n=>n>=data.limits[k]).map(n=>[n,'Уровень '+n])})
 }
 if(key==='support'){
   const box=group('Напоминания','Задайте возрастающие интервалы в минутах.')
   flag(box,d.support,'raid','Доступ рейд-лидеров')
   const fields=grid(box)
   ;['Штаб','Исполнитель','Лидер','Автор'].forEach((t,i)=>num(fields,d.support.times,i,t,1,43200))
   const replies=group('Быстрые ответы')
   const templates=d.support.templates,rows=el('div',replies)
   function render(){
     rows.replaceChildren()
     templates.forEach((value,i)=>{
       const row=el('div',rows,'','template-line')
       editField(row,'Ответ '+(i+1),value,'area',change(templates,i),{maxLength:500,required:true})
       action(row,'Удалить',()=>{templates.splice(i,1);render();update()})
     })
   }
   render()
   action(replies,'Добавить ответ',()=>{if(templates.length>=25)return toast('Максимум 25 ответов');templates.push('');render();rows.lastChild.querySelector('textarea').focus();update()})
 }
 if(key==='logmode'){
   const box=group('Подробность журнала')
   editField(box,'Режим',d.logmode,'select',change(d,'logmode'),{items:[['minimal','Минимальный'],['normal','Обычный'],['debug','Диагностика']]})
   link(box,'logging','Выбрать события')
 }
 if(key==='logging'){
   const box=group('События журнала','Отключение категории очищает очередь её неопубликованных записей. Отключение и правок, и удалений очищает кэш сообщений.')
   const fields=grid(box)
   const labels={discipline:'Дисциплина',security:'Безопасность',join:'Приветствия',leave:'Прощания',members:'Участники',voice:'Голос',edit:'Правки',delete:'Удаления',roles:'Роли',mod:'Модерация',structure:'Каналы и права',rooms:'Приваты',money:'Экономика',cup:'Турниры',actions:'Управление'}
   for(const k in d.logging)flag(fields,d.logging,k,labels[k]||k)
 }
}
const roleDisplayNames={'Лидер':'Лидер','Офицер':'CEO Лидер','Рейд-лидер':'Коллер','Комбатер':'Комбат','Пилот':'Пилот','Билдер':'Билдер','Электрик / Трубач':'Электрик','Сортировщик':'Сортировщик','Фармила':'Фермер','Фермер / Крафтер':'Фермер','Основа':'Мейн стак','Рекрут':'Основа','Гость':'Гость'}
