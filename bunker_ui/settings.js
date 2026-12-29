// The draft lives in the dashboard closure, scoped to one server and revision.
function actionError(e){
 return ({401:'Войдите заново',403:'Недостаточно прав',409:'Настройки изменились. Обновите страницу.',429:'Слишком много запросов. Повторите позже.',503:'Бот временно недоступен',500:'Ошибка сервера'})[e.message]||e.message
}
function pane(root,title,help){
 const box=el('section',root,'','setting-box')
 const head=el('div',box,'','setting-heading')
 el('h4',head,title)
 if(help){
   const info=el('details',head,'','compact-help')
   const icon=el('summary',info,'ⓘ');icon.title='Подробнее';icon.setAttribute('aria-label','Подробнее: '+title)
   el('p',info,help,'explain')
 }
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
 const label=el('label',root,'','edit-field')
 el('span',label,title,'field-title')
 const input=el(kind==='area'?'textarea':kind==='select'?'select':'input',label)
 if(kind==='select'){
   for(const [id,name] of options.items)input.add(new Option(name,id))
 }else if(kind!=='area')input.type=kind
 Object.assign(input,Object.fromEntries(Object.entries(options).filter(([k])=>k!=='items')))
 input.value=value??''
 const counter=kind==='area'&&options.maxLength?el('small',label,'','field-counter'):null
 const measure=()=>{if(counter)counter.textContent=input.value.length+' / '+options.maxLength}
 input.oninput=()=>{measure();change(kind==='number'?input.valueAsNumber:input.value)}
 measure()
 return input
}
function findBox(root,text,filter){
 const input=el('input',root,'','find-box');input.type='search';input.placeholder=text;input.setAttribute('aria-label',text)
 input.oninput=()=>filter(input.value.toLowerCase().trim());return input
}
// Shared searchable editor used by role, channel and category bindings.
// The navigation keeps the selected function after save; it never stores Discord IDs.
function bindingWorkbench(root,keys,{title,icon,status,detail,prefs,section}){
 if(!keys.length)return
 const shell=el('div',root,'','binding-workbench')
 const nav=el('div',shell,'','binding-nav')
 const navHead=el('div',nav,'','binding-nav-head');el('b',navHead,title)
 const tally=el('small',navHead)
 const search=findBox(nav,'Найти назначение',renderNav)
 const modes=el('div',nav,'','binding-modes')
 let onlyMissing=false
 const all=action(modes,'Все',()=>{onlyMissing=false;renderNav()})
 const missing=action(modes,'Не настроены',()=>{onlyMissing=true;renderNav()})
 const list=el('div',nav,'','binding-nav-list')
 const content=el('section',shell,'','binding-content')
 let selected=keys.includes(prefs?.bindingSelection?.[section])?prefs.bindingSelection[section]:keys[0]
 function renderNav(){
   list.replaceChildren()
   const statuses=keys.map(k=>[k,status(k)])
   tally.textContent=statuses.filter(([,s])=>s.tone==='ok').length+' / '+keys.length
   all.setAttribute('aria-pressed',String(!onlyMissing));missing.setAttribute('aria-pressed',String(onlyMissing))
   const q=search.value.trim().toLowerCase()
   for(const [k,s] of statuses){
     const name=roleDisplayNames[k]||k
     if(onlyMissing&&s.tone==='ok'&&k!==selected||q&&!(name+' '+s.text+' '+k).toLowerCase().includes(q))continue
     const item=action(list,'',()=>{
       selected=k
       if(prefs){prefs.bindingSelection??={};prefs.bindingSelection[section]=k;prefs.persist?.()}
       refresh()
     },'binding-nav-item')
     item.dataset.bindingKey=k;item.setAttribute('aria-pressed',String(k===selected))
     item.insertAdjacentHTML('afterbegin',symbol(icon(k)))
     const labels=el('span',item,'','binding-nav-label')
     el('b',labels,name);el('small',labels,s.text)
     const dot=el('i',item,'','binding-dot '+s.tone);dot.title=s.text
   }
   if(!list.children.length)el('p',list,'Нет совпадений.','binding-empty')
 }
 function refresh(){
   renderNav();content.replaceChildren();detail(content,selected,refresh)
 }
 refresh()
}
function bindingObject(parent,id,name,icon,status){
 const row=el('div',parent,'','binding-object')
 const mark=el('div',row,'','binding-object-icon');mark.insertAdjacentHTML('afterbegin',symbol(icon))
 const copy=el('div',row,'','binding-object-label')
 el('b',copy,name||'Объект недоступен')
 if(status)el('small',copy,status,'binding-object-state')
 const meta=el('details',copy,'','binding-id');el('summary',meta,'ID объекта');el('small',meta,id)
 const tools=el('div',row,'','binding-object-actions')
 return {row,tools}
}
function bindingPicker(parent,choices,icon,remember,render){
 const head=el('div',parent,'','binding-picker-head')
 el('h5',head,'Доступные объекты Discord')
 const count=el('small',head)
 let limit=remember.limit||8
 const query=findBox(parent,'Поиск по названию или ID',()=>{remember.q=query.value;limit=8;remember.limit=limit;draw()})
 query.value=remember.q||''
 const results=el('div',parent,'','binding-objects')
 function draw(){
   results.replaceChildren()
   const q=query.value.toLowerCase().trim()
   const filtered=choices.filter(([id,name])=>(name+' '+id).toLowerCase().includes(q))
   count.textContent=filtered.length+' доступно'
   if(!filtered.length){el('p',results,'Нет подходящих объектов.','binding-empty');return}
   for(const [id,name] of filtered.slice(0,limit)){
     const {row,tools}=bindingObject(results,id,name,icon)
     render(tools,id,row)
   }
   if(filtered.length>limit)action(results,'Показать ещё · '+(filtered.length-limit),()=>{limit+=8;remember.limit=limit;draw()},'binding-more')
 }
 draw()
}
function moduleCards(root,data,d,draw,update,prefs){
 const specs={
 welcome:['MessageSquare','Встречайте новичков и отправляйте прощания.','greetings','Приветствия'],
 voice:['Headphones','Личные голосовые каналы и управление доступом.','rooms','Приватные комнаты'],
 events:['Radio','Тревоги, сборы клана и награды за явку.','rates','Сборы и рейды'],
 wipe_center:['Flag','План, задачи, готовность, архив и ручная публикация в Discord.','wipe_center','WIPE CENTER'],
 tickets:['Ticket','Обращения, шаблоны и сроки ответа.','support','Поддержка'],
 guests:['Users','Гостевой вход и доступ кандидатов.','roles','Гостевой вход'],
 core:['Activity','Помощник для участников в Discord.','channels','ИИ CORE'],
 cups:['Trophy','Форматы 1×1, 2×2, 3×3 и 5×5, судьи и титулы.','tournaments','Турниры'],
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
     if(installLocked&&!tariffLocked)action(bottom,'Подключить →',()=>draw('setup'),'jump')
     else if(tariffLocked)el('a',bottom,'Запросить доступ','button').href=bunkerSupport
     else action(bottom,['channels','roles','cats'].includes(to)?'Привязки ↗':'Настроить →',()=>draw(to),'jump')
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
 note('Выберите модули. Недостающие каналы и категории бот создаст после подтверждения. Роли клана привязываются вручную.')
 const stages=[['preflight','Проверка'],['prepare_discord','Подготовка'],['create_structure','Структура'],['publish_panels','Панели'],['complete','Готово']]
 const operation=w.operation
 const operationStep=operation?.status==='complete'?'complete':operation?.last_step||operation?.step||'preflight'
 const activeStage=Math.max(0,stages.findIndex(([id])=>operationStep.startsWith(id)))
 const stepper=el('ol',form,'','install-stepper')
 for(const [index,[id,title]] of stages.entries()){
   const item=el('li',stepper,'','install-step')
   item.dataset.state=index<activeStage||operation?.status==='complete'&&index===activeStage?'done':index===activeStage?'active':'todo'
   el('span',item,String(index+1),'install-step-number')
   el('span',item,title)
 }
 if(operation&&operation.status!=='complete'){
   const state=operation.status==='interrupted'?'Установка прервана после перезапуска':'Установка выполняется или ожидает проверки'
   note(state+' · шаг: '+(stages.find(([id])=>operationStep.startsWith(id))?.[1]||operation.step||'неизвестен')+'.')
 }
 const links=el('div',form,'','actions')
 for(const [key,title] of Object.entries({diagnostics:'Диагностика',roles:'Роли',cats:'Категории',channels:'Каналы',matrix:'Полномочия'}))if(!(data.demo&&key==='diagnostics')&&(key!=='matrix'||data.config.matrix))action(links,title,()=>draw(key))
 if(w.report){
   const report=el('details',form,'','compact-changes installation-report')
   const summary=el('summary',report)
   summary.insertAdjacentHTML('afterbegin',symbol('ScrollText'))
   el('span',summary,w.report.startsWith('Готово')?'Последняя установка завершена · открыть отчёт':'Последняя операция · открыть отчёт')
   const body=el('div',report,'','installation-report-body')
   el('p',body,w.report)
 }
 if(w.operations?.length){
   const history=el('details',form,'','compact-changes operation-history')
   const summary=el('summary',history)
   summary.insertAdjacentHTML('afterbegin',symbol('ScrollText'))
   el('span',summary,'История операций · '+w.operations.length)
   const list=el('div',history,'','operation-history-list')
   const statusLabels={running:'Выполняется',complete:'Завершено',failed:'Ошибка',interrupted:'Прервано'}
   for(const row of w.operations){
     const item=el('div',list,'','operation-history-row')
     item.dataset.status=row.status||'unknown'
     const head=el('div',item,'','operation-history-head')
     el('b',head,statusLabels[row.status]||'Неизвестно')
     el('small',head,new Date((row.updated||row.started||0)*1000).toLocaleString('ru-RU'))
     el('span',item,(row.kind||'Операция')+' · шаг '+(row.last_step||row.step||'неизвестен'),'operation-history-step')
     if(row.error)el('p',item,row.error,'operation-history-error')
   }
   action(history,'Обновить статус',()=>draw('setup'),'secondary')
 }
 if(w.pending?.structure)note('Структура создана. При тех же настройках бот проверит уже опубликованные панели и продолжит с незавершённых.')
 if(w.pending||w.unapplied?.length)note(w.fresh?'Пересборка прервана. Продолжите её с сохранённых объектов.':'Операция не завершена. Сверьте выбранные модули и повторите предпросмотр.')
 if(w.pending&&!w.fresh&&['install','fresh'].includes(w.operation?.kind))
   action(form,w.operation.status==='interrupted'?'Продолжить операцию':'Повторить установку',()=>review(w.operation.kind),'primary')
 if(w.unapplied?.length&&!w.fresh)action(form,'Проверить незавершённые переключения',()=>review('resume'),'primary')
 if(w.wait){
   const counter=el('p',form),end=Date.now()+1000*w.wait
   function countdown(){
     const left=Math.max(0,Math.ceil((end-Date.now())/1000))
     counter.textContent=left?'Изменить состав можно через '+left+' с. Предпросмотр доступен сейчас.':'Можно применить установку.'
     if(left&&form.isConnected)setTimeout(countdown,1000)
   }
   countdown()
 }
 el('h4',form,'Шаблон и модули')
 const preset=el('select',form),templates={'Пользовательский':w.pending?.selected||w.selected,'Минимальный':[],'Небольшой клан':['clan','events','social'],'Большой клан':['clan','events','social','tickets','voice','progress','security','moderation','welcome','guests'],'Киберспортивный':['events','progress','social','voice','cups','moderation']}
 preset.setAttribute('aria-label','Шаблон установки')
 for(const name of Object.keys(templates))el('option',preset,name)
 const grid=el('div',form,'','grid module-grid06')
 for(const [key,title] of Object.entries(w.labels)){
   const row=el('label',grid),box=boxes[key]=el('input',row)
   box.type='checkbox';box.disabled=key==='hq'||!w.available.includes(key)
   box.onchange=()=>{preset.selectedIndex=0;invalidate()}
   const label=el('span',row,title+(w.available.includes(key)?'':' • недоступно'))
   if(w.statuses?.[key]){
     const status=el('small',label,'Сейчас · '+w.statuses[key],'module-state')
     if(['Нужны привязки','Не применён'].includes(w.statuses[key]))status.classList.add('attention')
   }
   row.dataset.module=key;row.tabIndex=-1
   const ic={hq:'TowerControl',clan:'Users',events:'Radio',voice:'Headphones',tickets:'Ticket',security:'Lock',progress:'Trophy',moderation:'Shield',automation:'Settings',music:'Mic',wipe_center:'CalendarDays',social:'MessageSquare',guests:'Users',welcome:'Flag',updates:'Send',cups:'Trophy'}
   row.insertAdjacentHTML('afterbegin',symbol(ic[key]||'Boxes'))
   if(box.disabled&&key!=='hq')row.title='Недоступно по условиям тарифа. Уточните доступ в поддержке.'
   if(key==='wipe_center')row.title='Самостоятельный модуль. План, готовность, задачи и канал «вайпы». Сборы не требуются.'
 }
 if(w.available.length<Object.keys(w.labels).length){
   const help=el('div',form,'','dependency')
   el('b',help,'Ограничение тарифа')
   el('span',help,'Для недоступных модулей запросите доступ у разработчика.')
   el('a',help,'Узнать о PRO','button').href=bunkerSupport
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
 const fileBox=el('div',form,'','template-file')
 const fileLabel=el('label',fileBox,'','template-file-label')
 const file=el('input',fileLabel);file.type='file';file.accept='.json';file.id='bunker-template-file'
 el('span',fileLabel,'Выбрать JSON-шаблон','template-file-choose')
 const fileName=el('span',fileLabel,'Файл не выбран','template-file-name')
 el('small',fileLabel,'до 8 КБ · только разделы','template-file-meta')
 file.onchange=async()=>{
   invalidate()
   fileName.textContent=file.files[0]?.name||'Файл не выбран'
   try{
     if(!file.files[0]||file.files[0].size>8192)throw Error()
     const doc=JSON.parse(await file.files[0].text())
     if(doc.version!==4||!Array.isArray(doc.selected)||!doc.selected.every(k=>w.available.includes(k)))throw Error()
     preset.selectedIndex=0;choose(doc.selected)
   }catch{el('p',result,'Проверьте файл шаблона и доступность модулей по тарифу.','warn')}
 }
 const reviewButton=action(form,w.fresh?'Продолжить пересборку':'Предпросмотр установки',()=>review(w.fresh?'fresh':'install'),'primary')
 const dock=el('div',form,'','savebar dock');dock.hidden=true
 el('div',dock,'Есть несохранённые изменения')
 action(dock,'Сбросить',()=>{choose(w.pending?.selected||w.selected);preset.selectedIndex=0;result.replaceChildren();form.dispatchEvent(new Event('clean'))})
 action(dock,'Проверить и сохранить',()=>reviewButton.click(),'primary')
 form.addEventListener('draft',()=>dock.hidden=false)
 form.addEventListener('clean',()=>dock.hidden=true)
 if(!data.demo){
   note('Обычная установка восстанавливает удалённые каналы. Для новой структуры выберите модули и нажмите «Пересобрать с нуля». Старые каналы останутся в Discord.')
   const rebuild=el('div',form,'','wizard-actions')
   const freshButton=action(rebuild,'Пересобрать с нуля',()=>review('fresh'),'danger')
   freshButton.setAttribute('aria-label','Пересобрать структуру с нуля')
   action(rebuild,'Начать только со Штаба',()=>{invalidate();preset.selectedIndex=0;choose([]);review('fresh')},'secondary')
 }
 const tools=el('details',form);el('summary',tools,'Сброс и удаление структуры')
 el('p',tools,'Перед применением создаётся резервная копия. Удаление каналов уничтожит их переписку. Восстановить её из копии нельзя.')
 tools.hidden=!!data.demo
 const target=el('select',tools)
 for(const [k,v] of Object.entries(w.labels))if(k!=='hq')el('option',target,v).value=k
 target.onchange=invalidate
 for(const [k,v] of Object.entries({module:'Сброс параметров раздела',remove:'Удаление структуры отключённого раздела',settings:'Сброс общих настроек',stats:'Новый период статистики',panels:'Обновление панелей'})){
   const button=action(tools,v,()=>review(k),k==='remove'?'danger':'secondary')
   if(k==='remove')button.setAttribute('aria-label','Удалить структуру отключённого раздела')
 }
 const result=el('div',form);result.setAttribute('aria-live','polite')
 async function review(kind){
   if(form.dataset.busy)return
   form.dataset.busy='1'
   const btn=document.activeElement?.closest('button')||reviewButton
   btn.setAttribute('aria-busy','true');btn.disabled=true
   result.replaceChildren();const out=el('div',result);const sk=Desk.skeleton(out)
   try{
     const plan=await api('installation',{op:'preview',kind,target:target.value,selected:selected(),rev:data.rev})
     if(!out.isConnected)return
     dock.hidden=true
     el('h4',out,'Проверьте изменения')
     out.scrollIntoView({block:'center'})
     const preview=el('details',out,'','compact-changes installation-report')
     preview.open=true
     el('summary',preview,'Операции · '+plan.lines.length)
     const operations=el('div',preview,'','installation-report-body')
     for(const line of plan.lines)el('p',operations,line)
     const confirmButton=action(out,'Подтвердить и применить',async()=>{
       if(kind==='remove'&&!confirm('Удалить перечисленные каналы вместе с перепиской?'))return
       const lock=Array.from(form.querySelectorAll('input,button,select')).filter(x=>!x.disabled)
       confirmButton.setAttribute('aria-busy','true');lock.forEach(x=>x.disabled=true)
       try{
         const done=await api('installation',{op:'apply',token:plan.token})
         form.dispatchEvent(new Event('clean'))
         out.replaceChildren();el('p',out,done.report)
         if(form.isConnected){dashboard(await api('state'));toast('Изменения применены. Отчёт доступен в разделе «Модули».')}
       }catch(e){
         out.replaceChildren();el('p',out,Desk.message(e)+' Сверьте результат перед новой попыткой.','warn')
         do57(out,'Сверить с сервером',async()=>{
           const current=await api('state')
           if(!form.isConnected||current.gid!==data.gid)return
           if(current.rev!==data.rev){
             if(!confirm('Состояние сервера изменилось. Загрузить сохранённые параметры и закрыть этот черновик?'))return
             form.dispatchEvent(new Event('clean'));dashboard(current)
           }else review(kind)
         })
       }
       finally{lock.forEach(x=>x.disabled=false)}
     },'primary')
   }catch(e){
     if(out.isConnected){el('p',out,Desk.message(e),'warn');Desk.failure(e,()=>review(kind))}
   }finally{sk.remove();btn.disabled=false;btn.removeAttribute('aria-busy');delete form.dataset.busy}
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
   const warnings=[...new Set(data.access_warnings||[])]
   if(warnings.length){
     const changes=el('details',page,'','compact-changes')
     const summary=el('summary',changes,'')
     summary.insertAdjacentHTML('afterbegin',symbol('ScrollText'))
     el('span',summary,'Изменения прав вручную · '+warnings.length)
     for(const warning of warnings)el('p',changes,warning)
   }
   const eligible=new Set(data.pools.roles.map(([id])=>id))
   const names=Object.keys(d.bindings)
   const queryState={}
   const status=k=>{
     const row=d.bindings[k]
     if(row.primary)return {tone:eligible.has(row.primary)&&!data.role_attention?.includes(k)?'ok':'warn',text:pool.get(row.primary)||'Роль недоступна'}
     return row.extra.length?{tone:'warn',text:'Без автовыдачи · '+row.extra.length}:{tone:'empty',text:'Не привязано'}
   }
   bindingWorkbench(page,names,{title:'Роли BUNKER',icon:k=>k==='Тех. администратор'?'Key':'Shield',status,prefs,section:key,
     detail(body,k,refresh){
       const row=d.bindings[k],selected=[...new Set([row.primary,...row.extra].filter(Boolean))]
       const top=el('div',body,'','binding-detail-head')
       const title=el('div',top);el('small',title,'РОЛЬ BUNKER');el('h4',title,roleDisplayNames[k]||k)
       el('span',top,row.primary?(status(k).tone==='ok'?'Автовыдача настроена':'Проверьте автовыдачу'):'Без автовыдачи','binding-state '+status(k).tone)
       if(data.role_attention?.includes(k))el('p',body,'Одна из ролей удалена. Проверьте привязки.','warn')
       if(k==='Тех. администратор')el('p',body,'Все привязанные роли получат полный доступ к управлению BUNKER.','warn')
       const used=new Set(Object.entries(d.bindings).filter(([n])=>n!==k).flatMap(([,v])=>[v.primary,...v.extra]))
       function mark(primary,extra){
         row.primary=primary;row.extra=k==='Гость'?[]:[...new Set(extra.filter(v=>v&&v!==primary))]
         update();refresh()
       }
       function makePrimary(id){mark(id,[row.primary,...row.extra])}
       const bound=el('div',body,'','binding-bound')
       const head=el('div',bound,'','binding-picker-head');el('h5',head,'Привязанные роли');el('small',head,selected.length+' распознаются')
       if(!selected.length)el('p',bound,'Выберите роль Discord ниже.','binding-empty')
       for(const id of selected){
         const primary=id===row.primary
         const {row:card,tools}=bindingObject(bound,id,pool.get(id),'Shield',primary?'Основная · выдаётся ботом':'Дополнительная · распознаётся')
         card.classList.toggle('is-primary',primary)
         if(primary&&!eligible.has(id))el('small',card,'Недоступна для выдачи — проверьте иерархию','binding-warning')
         if(primary&&k!=='Гость')action(tools,'Только распознавание',()=>mark('',[id,...row.extra]))
         if(!primary&&eligible.has(id))action(tools,'Сделать основной',()=>makePrimary(id),'binding-main-action')
         action(tools,'Отвязать',()=>mark(primary?'':row.primary,row.extra.filter(v=>v!==id)),'binding-unlink')
       }
       const choices=[...pool].filter(([id])=>!used.has(id)&&!selected.includes(id)&&(k!=='Гость'||eligible.has(id)))
       choices.sort((a,b)=>a[1].localeCompare(b[1],'ru'))
       bindingPicker(body,choices,'Shield',queryState[k]??={},(tools,id)=>{
         if(k!=='Гость')action(tools,'Привязать',()=>mark(row.primary,[...row.extra,id]))
         if(eligible.has(id))action(tools,k==='Гость'?'Назначить':'Сделать основной',()=>makePrimary(id),'binding-main-action')
       })
     }})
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
   let customOnly=false
   const customFilter=action(box,'Только настроенные',()=>{customOnly=!customOnly;customFilter.setAttribute('aria-pressed',String(customOnly));render()},'matrix-filter')
   customFilter.setAttribute('aria-pressed','false')
   const advanced=el('details',box,'','fold matrix-tools');el('summary',advanced,'Копирование и сброс правил')
   const source=editField(advanced,'Скопировать правила действия',ids[0],'select',()=>{},{items:ids.map(k=>[k,label(k)])})
   const target=editField(advanced,'В действие',ids[1],'select',()=>{},{items:ids.map(k=>[k,label(k)])})
   function changeMatrix(){update();render()}
   action(advanced,'Скопировать в черновик',()=>{
     if(Object.hasOwn(d.matrix,source.value))d.matrix[target.value]=[...d.matrix[source.value]]
     else delete d.matrix[target.value]
     changeMatrix()
   })
   action(advanced,'Сбросить все правила',()=>{if(confirm('Вернуть стандартные права в черновике?')){d.matrix={};changeMatrix()}})
   const preview=el('details',box,'','compact-changes');preview.hidden=true
   const previewTitle=el('summary',preview,'Изменения в черновике')
   const previewBody=el('div',preview)
   const log=el('details',box,'','compact-changes')
   el('summary',log,'Последние изменения доступа · '+(data.permission_history||[]).length)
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
     preview.hidden=!changed.length;previewTitle.textContent='Изменения в черновике · '+changed.length
     previewBody.replaceChildren();for(const k of changed)el('p',previewBody,label(k)+' → '+(d.matrix[k]?(d.matrix[k].map(title).join(', ')||'только администраторы'):'по умолчанию'))
     for(const k of ids.filter(k=>(!customOnly||Object.hasOwn(d.matrix,k))&&label(k).toLowerCase().includes(filter.value.toLowerCase()))){
       const row=el('details',list,'','matrix-row')
       const custom=Object.hasOwn(d.matrix,k)
       const summary=el('summary',row,'')
       const texts=el('span',summary,'','matrix-title');el('b',texts,label(k));el('small',texts,custom?(d.matrix[k].map(title).join(', ')||'Только администраторы'):hint(k))
       el('span',summary,custom?'Настроено':'Стандарт','binding-state '+(custom?'ok':'empty'))
       if(data.actions[k]===3)el('p',row,'Для этого действия сохраняется требование уровня руководства.')
       action(row,custom?'По умолчанию':'Выбрать роли',()=>{
         if(custom)delete d.matrix[k];else d.matrix[k]=[]
         changeMatrix()
         const next=[...list.children].find(n=>n.dataset.action===k);if(next)next.open=true
       })
       row.dataset.action=k
       if(custom){const roles=el('div',row,'','setting-grid');for(const n of names)toggleControl(roles,title(n),d.matrix[k].includes(n),on=>{
         d.matrix[k]=on?[...d.matrix[k],n]:d.matrix[k].filter(v=>v!==n)
         changeMatrix()
         const next=[...list.children].find(v=>v.dataset.action===k);if(next)next.open=true
       })}
     }
     if(!list.children.length)el('p',list,'Нет подходящих действий.','binding-empty')
   }
   render();return
 }
 if(['channels','roles','cats'].includes(key)){
   const box=group('Ручные привязки Discord','Выберите существующие объекты Discord для каждой функции. BUNKER не создаёт роли автоматически. Для одной роли или канала доступно одно назначение.')
   const keys=Object.keys(d[key]||{}),queryState={}
   if(!keys.length)return Desk.empty(box,'Нет доступных привязок','Включите нужные модули в мастере установки.','Быстрый старт',()=>draw('setup'))
   const choices=k=>data.pools[data.choices[key][k]]||[]
   const icon=k=>key==='cats'?'Folder':key==='roles'?'Shield':data.choices[key][k]==='voice'?'Headphones':'Hash'
   const status=k=>{
     const id=d[key][k],found=choices(k).find(([v])=>v===id)
     return found?{tone:'ok',text:found[1]}:id?{tone:'warn',text:'Объект недоступен'}:{tone:'empty',text:'Не назначено'}
   }
   bindingWorkbench(box,keys,{title:key==='cats'?'Категории BUNKER':key==='roles'?'Роли BUNKER':'Функции BUNKER',icon,status,prefs,section:key,
     detail(body,k,refresh){
       const id=d[key][k]
       const top=el('div',body,'','binding-detail-head')
       const name=el('div',top);el('small',name,key==='cats'?'КАТЕГОРИЯ':key==='roles'?'РОЛЬ':'КАНАЛ');el('h4',name,roleDisplayNames[k]||k)
       el('span',top,id?'Привязано':'Не назначено','binding-state '+status(k).tone)
       const bound=el('div',body,'','binding-bound');el('h5',bound,'Текущее назначение')
       function mark(value){d[key][k]=value;update();refresh()}
       if(id){
         const {tools}=bindingObject(bound,id,choices(k).find(([v])=>v===id)?.[1],icon(k))
         action(tools,'Отвязать',()=>mark(''),'binding-unlink')
       }else el('p',bound,'Выберите существующий объект Discord ниже.','binding-empty')
       const used=new Set(Object.entries(d[key]).filter(([n])=>n!==k).map(([,value])=>value))
       bindingPicker(body,choices(k).filter(([v])=>v!==id&&!used.has(v)).sort((a,b)=>a[1].localeCompare(b[1],'ru')),
         icon(k),queryState[k]??={},(tools,value)=>action(tools,id?'Заменить':'Привязать',()=>mark(value),'binding-main-action'))
       if(key!=='roles'&&id&&choices(k).some(([v])=>v===id)){
         const pairs=keys.filter(n=>n!==k&&d[key][n]&&data.choices[key][n]===data.choices[key][k]&&choices(k).some(([v])=>v===d[key][n]))
         if(pairs.length){
           const swap=el('details',body,'','compact-changes')
           el('summary',swap,'Поменять назначения местами')
           for(const n of pairs)action(swap,k+' ↔ '+n,()=>{
             const other=d[key][n]
             d[key][n]=id
             mark(other)
           })
         }
       }
     }})
   return
 }
 if(key==='voice'){
   if(!d.voice)return Desk.empty(form,'Голосовые награды недоступны','Проверьте установку модуля и права бота.','Быстрый старт',()=>draw('setup'))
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
   form.classList.add('split-preview');const sample=el('article',form,'','recruit-preview live-card');el('small',sample,'ПРЕДПРОСМОТР DISCORD');const h=el('h3',sample),status=el('p',sample),body=el('p',sample),button=el('span',sample,'','mock-cta')
   const img=el('img',sample);img.alt='Пример анимации набора';img.loading='lazy'
   function preview(){const c=d.clan;h.textContent=(c.recruiting?c.title:c.closed_title)||'Вступить в клан';status.textContent=(c.recruiting?'🟢 НАБОР ОТКРЫТ':'🔴 НАБОР ЗАКРЫТ')+' · '+c.tag+' '+c.name;body.textContent=c.recruiting?`${c.age}+ · ${c.hours} ч\n${c.note}\n${c.text}`:c.closed_text;button.textContent=c.recruiting?c.apply_label:'Набор закрыт';const src='/ui/recruit-'+(c.recruiting?'open':'closed')+'.gif';if(img.getAttribute('src')!==src)img.src=src}
   box.addEventListener('input',preview);box.addEventListener('change',preview);preview()
   if(plus)flag(box,plus,'minimum','Проверять минимальный возраст в анкете')
   link(box,'intake','Настроить анкету')
   if(!data.demo)link(box,'clanprofile','Карточка клана в публичном топе')
 }
 if(key==='intake'){
   const box=group('Вопросы в Discord','Первые два поля нужны для проверки возраста и Steam. Добавьте до трёх своих вопросов.')
   el('p',box,'1. Ник и возраст   ·   2. Steam или часы в Rust')
   const list=el('div',box),questions=d.questions
   form.classList.add('split-preview')
   const screen=Desk.preview(form,'Анкета в Discord')
   const kinds=[['text','Короткий ответ'],['long','Развёрнутый ответ'],['number','Целое число'],['url','Ссылка']]
   function sample(target,items){
     target.replaceChildren()
     el('b',target,'Заявка в клан')
     for(const [i,q] of [{title:'Ник и возраст',required:true},{title:'Steam или часы в Rust',required:true},...items].entries()){
       el('p',target,(i+1)+'. '+(q.title||'Новый вопрос')+(q.required?' *':''))
       el('small',target,new Map(kinds).get(q.kind)||'Короткий ответ','mock-input')
     }
   }
   function edit(i){
     const add=i===questions.length,value=add?{title:'',kind:'text',required:true}:{...questions[i]}
     const {box,close}=Desk.drawer('Вопрос '+(i+3))
     const title=editField(box,'Текст вопроса',value.title,'text',v=>value.title=v,{required:true,maxLength:40})
     const pick=editField(box,'Тип ответа',value.kind,'select',v=>value.kind=v,{items:kinds})
     const needed=toggleControl(box,'Обязательный',value.required,v=>value.required=v)
     const demo=Desk.preview(box,'Предпросмотр анкеты')
     function refresh(){value.kind=pick.value;value.required=needed.checked;const items=questions.slice();items[i]=value;sample(demo,items)}
     box.addEventListener('input',refresh);box.addEventListener('change',refresh);refresh()
     action(box,'В черновик',()=>{
       if(!Desk.valid(box))return
       questions[i]={...value,title:title.value.trim()};close(true);render();update()
     },'primary')
     title.focus()
   }
   function render(){
     sample(screen,questions)
     list.replaceChildren()
     function move(from,to){
       const [item]=questions.splice(from,1);questions.splice(to,0,item);render();update()
     }
     questions.forEach((question,i)=>{
       const line=el('div',list,'','entry57')
       el('b',line,(i+3)+'. '+question.title)
       el('p',line,new Map(kinds).get(question.kind)+(question.required?' · Обязательный':''))
       action(line,'Настроить вопрос',()=>edit(i))
       const buttons=el('div',line,'','segments')
       action(buttons,'↑ Выше',()=>move(i,i-1)).disabled=!i
       action(buttons,'↓ Ниже',()=>move(i,i+1)).disabled=i===questions.length-1
       action(buttons,'Удалить',()=>{questions.splice(i,1);render();update()}).disabled=questions.length===1
       line.draggable=true
       line.ondragstart=e=>e.dataTransfer.setData('application/x-bunker-question',String(i))
       line.ondragover=e=>e.preventDefault()
       line.ondrop=e=>{e.preventDefault();const n=e.dataTransfer.getData('application/x-bunker-question');if(n&&questions[n])move(+n,i)}
     })
     if(questions.length<3)action(list,'＋ Добавить вопрос',()=>edit(questions.length))
   }
   render()
   const rules=group('Отбор кандидатов')
   flag(rules,plus,'minimum','Проверять возраст по условиям клана');flag(rules,plus,'blockvac','Требовать Steam без VAC и игровых банов')
   const row=grid(rules)
   num(row,plus,'cooldown','Повторная заявка после отказа, ч · 0 отключает',0,720);num(row,plus,'trial','Испытательный срок, дней',0,90)
   el('small',rules,'Один кулдаун для анкет с сайта и Discord. Действует на одного кандидата в этом клане.')
   link(rules,'clan','Возраст и часы в Rust')
 }
 if(key==='alerts'){
   const squad=grid(group('Лимиты отряда','Количество мест по специализациям для новых сборов.'))
   for(const [k,t] of Object.entries({rocket:'Ракетчики',cover:'Прикрытие',build:'Строители',loot:'Лутеры'}))num(squad,d.squad,k,t,0,100)
   const box=group('Экстренные сборы')
   const row=grid(box)
   num(row,plus,'alarm','Между тревогами, с',30,3600);num(row,plus,'repeat','Повтор, мин · 0 отключает',0,45)
   const rust=group('BattleMetrics','До четырёх числовых ID через пробел.')
   editField(rust,'Серверы',plus.servers,'text',change(plus,'servers'),{pattern:'[0-9 ]*',maxLength:90})
   if(!data.demo)link(rust,'wipe_center','Планирование и публикация вайпа')
 }
 if(key==='theme'){
   const box=group('Оформление Discord')
   str(box,plus,'title','Заголовок штаба',40)
   editField(box,'Цвет карточки Rust',plus.color,'color',change(plus,'color'))
   str(box,plus,'rules','Текст над панелью устава',900,true)
   flag(box,plus,'gif','GIF на постоянных панелях и сборах')
   link(box,'greetings','Приветствия и прощания')
   form.classList.add('split-preview')
   const live=Desk.preview(form,'Предпросмотр Discord')
   function paint(){
     live.replaceChildren();live.style.borderLeftColor=plus.color
     el('b',live,plus.title||'Штаб клана');el('p',live,plus.rules||'Устав клана')
     el('small',live,plus.gif?'Панели с GIF':'Текстовые панели')
   }
   box.addEventListener('input',paint);box.addEventListener('change',paint);paint()
   if(!data.demo&&form.isConnected){
     const details=el('details',form,'','setting-box panel-settings')
     el('summary',details,'Отдельные панели Discord · PRO')
     const target=el('div',details)
     details.ontoggle=async()=>{
       if(!details.open||target.childElementCount)return
       const sk=Desk.skeleton(target)
       try{await panelStyleEditor(target,data.gid)}
       catch(e){
         if(e.message==='403'){
           el('p',target,'Для индивидуальной настройки кнопок и GIF нужен доступ PRO.')
           el('a',target,'Подключить PRO','button').href=bunkerSupport
         }else Desk.empty(target,'Редактор недоступен',Desk.message(e),'Повторить',()=>{target.replaceChildren();details.ontoggle()})
       }finally{sk.remove()}
     }
   }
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
   const preview=pane(split,'Предпросмотр Discord');preview.classList.add('sample','live-card')
   function show(){
     preview.querySelectorAll('section').forEach(x=>x.remove())
     for(const [label,value] of [['Вход',plus.welcome||'{user}, добро пожаловать в БУНКЕР!'],['Выход',plus.farewell||'До встречи, {user}! Спасибо за время вместе.']]){
       const msg=el('section',preview,'','preview-message')
       const active=label==='Вход'?d.logging.join:d.logging.leave
       msg.classList.toggle('muted',!active)
       el('small',msg,label+(active?'':' · отключено'))
       el('b',msg,'BUNKER')
       const channel=box.querySelector('select').selectedOptions[0]
       el('small',msg,(channel?.text||'')+(d.greetings.dm?' · ЛС':'')+(d.greetings.picture?' · GIF':'')+(d.greetings.links?' · Навигация':''))

       el('p',msg,value.replaceAll('{user}','@Игрок').replaceAll('{mention}','@Игрок').replaceAll('{server}',data.guild).replaceAll('{memberCount}',String(data.members)))
     }
   }
   show();form.oninput=show;form.addEventListener("change",show)
   const opts=group('Доставка','Личные уведомления учитывают предпочтения участника.')
   for(const [k,title] of [['join','Приветствовать при входе'],['leave','Прощаться при выходе']])flag(opts,d.logging,k,title)
   for(const [k,title] of [['dm','Дублировать уведомление в ЛС'],['picture','Показывать GIF-карточку'],['links','Добавлять кнопки навигации']])flag(opts,d.greetings,k,title)
   const row=grid(opts);num(row,d.greetings,'delay','Задержка, с',0,60);num(row,d.greetings,'delete','Удалить через, с · 0 оставить',0,86400)
 }
 if(key==='moderation'){
   const radio=group('Радиодисциплина','Кнопки в штабе отключают микрофоны только в текущем войсе. Лидер, коллеры, старшие, администраторы и боты защищены; действующие муты не снимаются.')
   d.moderation.radio??={minutes:5,operators:[],protected:[]}
   num(grid(radio),d.moderation.radio,'minutes','Автоматическое снятие, минут',1,30)
   for(const [k,title] of [['operators','Дополнительные роли управления'],['protected','Дополнительные защищённые роли']]){
     const fold=el('details',radio,'','rate-fold')
     const caption=el('summary',fold,title+' · '+d.moderation.radio[k].length)
     const roles=el('div',fold,'','binding-objects')
     const search=findBox(fold,'Найти роль Discord',paint)
     fold.insertBefore(search,roles)
     function paint(){
       roles.replaceChildren()
       const q=search.value.toLowerCase().trim()
       for(const [id,name] of (data.pools.recognition||data.pools.roles||[]).filter(([id,name])=>(id+' '+name).toLowerCase().includes(q))){
         toggleControl(roles,name,d.moderation.radio[k].includes(id),on=>{
           const chosen=d.moderation.radio[k]
           d.moderation.radio[k]=on?[...chosen,id]:chosen.filter(x=>x!==id)
           caption.textContent=title+' · '+d.moderation.radio[k].length
           update()
         })
       }
     }
     paint()
   }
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
   const safety=group('Защита от спама','Одна пауза для анонимных жалоб, жалоб на игроков и руководство. Описание должно содержать осмысленный текст.')
   d.support.cooldown??=15
   num(grid(safety),d.support,'cooldown','Кулдаун жалоб, минут',1,1440)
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
const roleDisplayNames={'Лидер':'Лидер','Офицер':'CEO Лидер','Рейд-лидер':'Коллер','Комбатер':'Комбат','Пилот':'Пилот','Билдер':'Билдер','Электрик / Трубач':'Электрик','Сортировщик':'Сортировщик','Фармила':'Фермер','Фермер / Крафтер':'Фермер','Основа':'Основа / Мейн стак','Рекрут':'Рекрут','Гость':'Гость'}
