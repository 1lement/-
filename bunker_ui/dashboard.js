let tab='overview'
function dashboard(data){
 activeGuild=data.gid
 page('Управление сервером',data.guild)
 main.classList.add('console5','workbench')
 const layout=el('div',main,'','layout'),aside=el('aside',layout),list=el('div',aside),body=el('article',layout)
 const tabs={overview:'Обзор',...hubTabs,tournaments:'Турниры',builder:'Конструктор',modules:'Модули',setup:'Быстрый старт',xp:'Опыт и уровни',rates:'Награды за сборы',rooms:'Приватные комнаты',greetings:'Приветствия',structure:'Каналы Discord',roleEdit:'Роли Discord',overwrites:'Права каналов',logging:'События журнала',intake:'Анкета кандидата',alerts:'Тревоги и вайпы',clan:'Клан и набор',roles:'Привязки ролей',matrix:'Матрица полномочий',channels:'Привязки каналов',cats:'Категории',support:'Поддержка',moderation:'Модерация',rights:'Права модераторов',voice:'Голосовые награды',steam:'Steam',logmode:'Журнал',diagnostics:'Диагностика',map:'Карта Rust',calc:'Калькуляторы',analytics:'Аналитика',people:'Сводка состава',leave:'Отпуска',interviews:'Собеседования',rules:'Автоматизации',rights57:'Доступ к панели',history:'Действия штаба',public:'Страница клана',look:'Внешний вид',copies:'Снимки настроек'}
 const prefs=preferences5(data.gid)
 if(!data.demo)tabs.wipe_center='WIPE CENTER'
 if(data.blocked?.includes('automation'))delete tabs.rules
 if(data.plan){const info=el('p',main,'BUNKER '+data.plan,'tier-note');if(data.plan==='Basic')el('a',info,'Получить PRO','button').href=bunkerSupport;layout.before(info)}
 if(!data.config.matrix)delete tabs.matrix
 const settings=new Set('modules setup clan roles matrix channels cats rights moderation voice support logmode xp rates logging rooms greetings theme intake alerts'.split(' '))
 if(data.demo){
   for(const k of Object.keys(tabs))if(!settings.has(k))delete tabs[k]
   const demo=el('div',main,'','demo-strip')
   el('b',demo,'Демо • Настройки сохраняются до перезагрузки страницы')
   if(location.hostname!=='127.0.0.1')accessLinks(demo)
   layout.before(demo)
 }
 let dirty=false,saving=false,draft=structuredClone(data.config)
 draft.modules??=Object.fromEntries(data.modules.map(([k,,on])=>[k,on]))
 data.config.modules??=structuredClone(draft.modules)
 const sections=()=>Object.fromEntries(Object.entries(draft).filter(([k,v])=>JSON.stringify(v)!==JSON.stringify(data.config[k])).map(([k,v])=>[k,['bindings','roles','channels','cats'].includes(k)?Object.fromEntries(Object.entries(v).filter(([n,id])=>JSON.stringify(data.config[k][n])!==JSON.stringify(id))):v]))
 const bar=el('div',main,'','savebar dock'),note=el('div',bar)
 bar.hidden=true
 note.setAttribute('role','status')
 const reset=action(bar,'Сбросить',()=>{
   if(body.querySelector('.panel-compose[data-dirty]')){toast('Сохраните правки отдельной панели или отмените их перед сбросом.');return}
   draft=structuredClone(data.config);dirty=false;draw(tab);update()
 })
 const save=action(bar,'Предпросмотр',persist,'primary')
 const conflict=el('section',layout,'','runtime-summary attention')
 layout.before(conflict);conflict.hidden=true
 conflict.setAttribute('role','alert')
 function resolveConflict(error){
   conflict.hidden=false;conflict.replaceChildren()
   el('b',conflict,Desk.message(error))
   do57(conflict,'Сравнить с сервером',async()=>{
     const current=await api('state')
     if(!layout.isConnected||current.gid!==data.gid)return
     const changed=Object.keys(sections())
     const differs=changed.filter(k=>JSON.stringify(data.config[k])!==JSON.stringify(current.config[k]))
     const title=k=>tabs[k==='bindings'?'roles':k]||k
     const prompt=differs.length?'На сервере изменены те же разделы ('+differs.map(title).join(', ')+'). Загрузить версию сервера и отменить правки в этих разделах?':'Загрузить текущие настройки? Ваши правки останутся в черновике.'
     if(!confirm(prompt))return
     const keep=changed.filter(k=>!differs.includes(k)&&Object.hasOwn(current.config,k))
     if(!keep.length){dashboard(current);return}
     Object.assign(data,current)
     draft=Object.assign(structuredClone(current.config),Object.fromEntries(keep.map(k=>[k,draft[k]])))
     conflict.hidden=true;update();draw(tab)
   })
   conflict.scrollIntoView({block:'center'})
 }
 function update(){
   const keys=Object.keys(sections())
   bar.hidden=!keys.length
   note.textContent='Есть несохранённые изменения · '+keys.length
   for(const a of list.querySelectorAll('a'))a.classList.toggle('edited',keys.includes(a.dataset.key)||(a.dataset.key==='roles'&&keys.includes('bindings')))
 }
 async function persist(){
   if(bar.hidden||saving||document.querySelector('dialog[open]'))return
   if(body.querySelector('.panel-compose[data-dirty]')){toast('Сначала сохраните оформление отдельной панели.');return}
   if(!Desk.valid(body.querySelector('form')))return
   const payload=sections()
   const view=Desk.dialog('Проверка изменений')
   el('p',view.box,'Сервер: '+data.guild+'. Просмотрите новые значения перед сохранением. До подтверждения сервер не изменится.')
   const diff=el('div',view.box,'','hud11-diff')
   let count=0
   const display=v=>v===undefined?'—':typeof v==='object'?JSON.stringify(v):String(v)
   function show(path,old,next){
     if(JSON.stringify(old)===JSON.stringify(next))return
     if(next&&typeof next==='object'&&!Array.isArray(next)&&old&&typeof old==='object'&&!Array.isArray(old)){
       for(const key of Object.keys(next))show(path+' / '+key,old[key],next[key])
       return
     }
     count++
     if(count>120)return
     const row=el('div',diff,'','hud11-diff-row')
     el('b',row,path)
     const compare=el('div',row,'','hud11-compare')
     const safe=v=>/token|secret|password|ключ|пароль/i.test(path)?'••••':display(v).slice(0,350)
     el('span',compare,'Было: '+safe(old))
     el('span',compare,'Будет: '+safe(next))
   }
   for(const [k,v] of Object.entries(payload))show(tabs[k==='bindings'?'roles':k]||k,data.config[k],v)
   if(count>120)el('p',diff,'И ещё '+(count-120)+' изменений.')
   const review=el('div',view.box,'','actions')
   action(review,'Продолжить редактирование',()=>view.close(true))
   action(review,'Применить к серверу',()=>{view.close(true);commit(payload)},'primary')
 }
 async function commit(payload){
   if(saving||!layout.isConnected)return
   const detach=['cats','channels'].flatMap(k=>Object.entries(payload[k]||{}).filter(([,id])=>!id).map(([name])=>name))
   if(detach.length&&!confirm('Снять привязки ('+detach.join(', ')+')? Объекты и сообщения в Discord останутся. Проверьте панели после сохранения.'))return
   if((payload.bindings||payload.matrix)&&!confirm('Применить изменения прав на сервере «'+data.guild+'»? Доступ участников будет пересчитан сразу.'))return
   save.setAttribute('aria-busy','true');saving=true;layout.inert=true;reset.disabled=save.disabled=true;save.textContent='Сохранение…'
   try{
     const next=await api('save',{rev:data.rev,version:data.version,sections:payload})
     if(next.gid!==activeGuild)throw Error('409')
     const y=scrollY,top=aside.scrollTop
     dashboard(next);window.scrollTo(0,y);main.querySelector('aside').scrollTop=top
     toast(data.demo?'Сохранено в демо':'Настройки сохранены')
   }catch(e){
     if(e.conflict)resolveConflict(e)
     else Desk.failure(e,()=>{if(save.isConnected)save.click()})
     note.textContent=Desk.message(e)
    }finally{save.removeAttribute('aria-busy');saving=false;layout.inert=false;reset.disabled=save.disabled=false;save.textContent='Предпросмотр'}
 }
 // A lone switch may commit in the background. Compound edits stay in the draft.
 function quick(form,input){
   if(input.closest('.panel-settings')||!settings.has(tab)||saving||dirty||!bar.hidden||!form.isConnected||!input.isConnected||!input.matches('[role=switch]')||['matrix','roles','channels','cats','intake','modules','setup'].includes(tab))return
   if(!form.checkValidity())return
   form.quickTarget=input
 }
 async function flush(form,input){
   if(form.quickTarget!==input)return
   form.quickTarget=null
   const changes=sections(),keys=Object.keys(changes)
   if(saving||keys.length!==1||!form.isConnected)return
   const k=keys[0],value=structuredClone(changes[k])
   const y=scrollY
   saving=true;form.inert=true;bar.hidden=true
   input.closest('label').setAttribute('aria-busy','true')
   const choice=input.checked
   try{
     const next=await api('save',{rev:data.rev,version:data.version,sections:{[k]:value}})
     if(next.gid!==activeGuild)throw Error('409')
     data.rev=next.rev;data.version=next.version
     data.config[k]=structuredClone(next.config[k])
     if(JSON.stringify(next.config[k])!==JSON.stringify(draft[k])){draft[k]=structuredClone(next.config[k]);saving=false;draw(tab);scrollTo(0,y)}
     toast(data.demo?'Сохранено в демо':'Настройка сохранена')
   }catch(e){
     input.checked=!choice
     if(form.isConnected){
       draft=structuredClone(data.config)
       saving=false
       const at=[...form.querySelectorAll('[role=switch]')].indexOf(input)
       draw(tab);scrollTo(0,y)
       const target=body.querySelectorAll('[role=switch]')[at]
       target?.closest('label').classList.add('rollback')
       if(e.conflict){draft[k]=value;update();resolveConflict(e)}
       else Desk.failure(e,()=>{if(target?.isConnected&&target.checked!==choice)target.click()})
     }
   }finally{
     saving=false;form.inert=false;input.closest('label')?.removeAttribute('aria-busy')
     if(form.isConnected)update()
   }
 }
 const requested=new URLSearchParams(location.search).get('section')
 if(Object.hasOwn(tabs,requested))tab=requested
 if(!Object.hasOwn(tabs,tab))tab=Object.keys(tabs)[0]
 function draw(key){
   if(saving||!Object.hasOwn(tabs,key))return
   if(body.querySelector('button[aria-busy=true]')){toast('Дождитесь завершения операции.');return}
   if(document.querySelector('dialog[open]'))return
   const oldForm=body.querySelector('form')
   if(oldForm&&settings.has(tab)&&key!==tab&&!Desk.valid(oldForm))return
   if(dirty&&!confirm('Отменить несохранённые изменения в текущем разделе?'))return
   if((!settings.has(key)||(data.wizard&&['setup','modules'].includes(key)))&&Object.keys(sections()).length){
     toast('Сохраните изменения или отмените их перед открытием этого раздела.');return
   }
   dirty=false;tab=key;body.replaceChildren()
   const url=new URL(location.href);url.searchParams.set('section',key);history.replaceState(null,'',url)
   for(const a of list.querySelectorAll('a')){
     a.classList.toggle('active',a.dataset.key===key)
     if(a.dataset.key===key)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')
   }
   aside.classList.remove('expanded');menu.textContent='☰  '+tabs[key];menu.setAttribute('aria-expanded','false')
   body.classList.toggle('overview5',key==='overview')
   body.classList.toggle('custom-view',settings.has(key))
   const heading=el('h3',body,tabs[key])
   const star=action(heading,'',()=>{
     prefs.star=prefs.star.includes(key)?prefs.star.filter(k=>k!==key):[...prefs.star,key]
     prefs.persist();filter();mark()
   })
   function mark(){star.textContent=prefs.star.includes(key)?'★':'☆';star.title='Избранное';star.setAttribute('aria-pressed',String(prefs.star.includes(key)))}
   mark()
   const form=el('form',body)
   form.dataset.section=key
   form.addEventListener('change',e=>quick(form,e.target),true)
   form.addEventListener('change',e=>flush(form,e.target))
   const busy=()=>Desk.skeleton(form)
   const load=task=>{
     const sk=busy()
     task().catch(e=>{
       if(!form.isConnected)return
       const text=e.message==='403'?'Раздел требует прав или подключения модуля.':Desk.message(e)
       Desk.empty(form,'Раздел недоступен',text,e.message==='403'?'Проверить модули':'Повторить',()=>draw(e.message==='403'?'modules':key),'Lock')
     }).finally(()=>sk.remove())
   }
   form.onsubmit=e=>e.preventDefault()
   form.addEventListener('revision',e=>{dirty=false;if(e.detail!==undefined)data.rev=e.detail})
   form.addEventListener('refresh-config',e=>{
     const fresh=e.detail
     if(!form.isConnected||fresh.gid!==data.gid)return
     Object.assign(data,fresh);draft=structuredClone(fresh.config);dirty=false;update()
   })
   form.addEventListener('draft',()=>dirty=true)
   form.addEventListener('clean',()=>dirty=false)
   if(oldForm)window.scrollTo(0,0)
   if(key==='builder'&&!data.demo&&!data.pools?.text?.length){
     Desk.empty(form,'Каналы недоступны','Проверьте права бота и назначьте текстовый канал.','Привязки каналов',()=>draw('channels'),'Hash')
     return
   }
   if(['roles','channels','setup','modules','structure','roleEdit'].includes(key)&&!data.demo){
     const noRole=data.wizard?.tech===false,revoked=data.role_attention?.length
     if((noRole||revoked)&&key!=='roles'){
       const hint=el('div',form,'','dependency')
       el('b',hint,'Роли');el('span',hint,revoked?'Привязанные роли недоступны.':'Не назначен технический администратор.')
       action(hint,'Назначить роль',()=>draw('roles'))
     }
   }
   if(key==='wipe_center'){
     if(!draft.modules.wipe_center){
       el('p',form,'WIPE CENTER отключён. Текущий план и архив сохранятся до повторного включения.')
       action(form,'Настроить модули',()=>draw('setup'))
       return
     }
     const panel=el('section',form,'','card')
     load(()=>wipeCenter(panel,activeGuild,async next=>{
       data.rev=next.guildRev
       for(const cfg of [draft,data.config])if(cfg.plus)cfg.plus.wipe=next.wipe
       dirty=false
       try{
         const fresh=await api('state')
         if(form.isConnected)form.dispatchEvent(new CustomEvent('refresh-config',{detail:fresh}))
       }catch{toast('План сохранён. Обновите панель перед изменением других настроек.')}
     }))
     return
   }
   if(data.wizard&&['modules','setup'].includes(key)){
     update()
     if(!bar.hidden){el('p',form,'Сохраните или отмените изменения настроек перед запуском мастера.');return}
     return wizard04(form,data,draw)
   }
   if(settings.has(key)){
     settingsPage(form,key,data,draft,draw,update,prefs)
     form.onsubmit=e=>{e.preventDefault();persist()}
     update();return
   }
   if(['structure','roleEdit','overwrites'].includes(key)){
     load(()=>discordPage(form,key,data));return
   }
   const note=t=>el('p',form,t)
   if(['map','calc','analytics','people','leave','interviews','rules','rights57','history','public','look','copies'].includes(key)){
 form.oninput=null
 form.addEventListener('draft',()=>dirty=true)
 form.addEventListener('revision',()=>dirty=false)
 form.onsubmit=e=>e.preventDefault()

 load(()=>studio57(form,key==='rights57'?'rights':key,data.gid));return
 }
 if(key==='tournaments'){load(()=>arenaPanel(form,draw));return}
 if(key in hubTabs){form.oninput=e=>{if(e.target.type!=='search'&&!['roster','recruit','recruit_archive','reports'].includes(key))dirty=true};load(()=>hub(form,key));return}
 if(key==='overview'){command(form,data,draw,prefs);return}
 if(key==='builder'){form.oninput=()=>dirty=true;builder(form,data,()=>dirty=false);return}

   if(key==='diagnostics'){
 const results=el('section',form,'','card')
 results.setAttribute('aria-live','polite')
 const summary=el('p',form)
 const links=el('div',form,'','actions')
 const show=rows=>{
   results.replaceChildren()
   links.replaceChildren()
   const warnings=rows.filter(t=>/^❌|^⚠/.test(t))
   const pass=rows.filter(t=>t.startsWith('✅')).length,fail=rows.filter(t=>t.startsWith('❌')).length
   summary.textContent='Успешно · '+pass+' / Проблем · '+fail+' / Предупреждений · '+(warnings.length-fail)
   do57(links,'Скачать отчёт',()=>download57('BUNKER-check.txt',rows.join('\n')))
   action(links,'Роли',()=>draw('roles'));action(links,'Каналы',()=>draw('channels'))
   action(links,'Модули',()=>draw('modules'))
   el('a',links,'Поддержка','button').href='/inbox'
   el('strong',results,'Проверено '+rows.length+' · требуют внимания '+warnings.length)
   const detail=el('details',results,'','compact-changes')
   el('summary',detail,'Полный отчёт диагностики')
   const body=el('div',detail,'','installation-report-body')
   for(const t of rows)el('p',body,t)
   if(warnings.length){const problems=el('details',results,'','compact-changes');problems.open=true;el('summary',problems,'Проблемы и предупреждения · '+warnings.length);const list=el('div',problems,'','installation-report-body');for(const t of warnings)el('p',list,t)}
 }
 if(data.wizard&&!data.demo)do57(form,'Проверить и исправить',async()=>{
   const rows=await api('diagnostics',{rev:data.rev})
   show(rows)
   if(data.wizard.fresh)throw Error('Продолжите пересборку в разделе «Модули».')
   const selected=data.wizard.pending?.selected||data.wizard.selected
   if(selected.some(k=>!data.wizard.available.includes(k)))throw Error('Проверьте ограничения тарифа в быстром старте.')
   const plan=await api('installation',{op:'preview',kind:'install',selected,rev:data.rev})
   el('h4',results,'План восстановления')
   for(const line of plan.lines)el('p',results,line)
   el('p',results,'Установка создаст недостающие каналы и категории и обновит панели. Ошибки прав и ролей требуют ручной настройки.')
   do57(results,'Подтвердить восстановление',async()=>{
     if(!confirm('Сделать резервную копию и применить показанный план?'))return
     await api('installation',{op:'apply',token:plan.token})
     location.reload()
   },'primary')
 })
 note('Сообщество · '+(data.community?'включено':'выключено')+' / Администратор · '+(data.administrator?'есть':'нет'))
 const btn=el('button',form,'Запустить проверку');btn.type='button'
 btn.onclick=async()=>{btn.disabled=true;btn.setAttribute('aria-busy','true');try{const rows=await api('diagnostics',{rev:data.rev})
 show(rows)
 }catch(e){Desk.failure(e,()=>btn.click())}finally{btn.disabled=false;btn.removeAttribute('aria-busy')}}
 return
 }
 if(key==='steam'){
 note(data.steam?'Ключ сохранён. Для проверки используйте /settings → Steam.':'Ключ не подключён. Доступна ручная проверка.')
 const btn=el('button',form,'Подключить или заменить');btn.type='button'
 btn.onclick=()=>Desk.run(btn,()=>api('steam',{}).then(r=>location.assign(r.url)))
 el('a',form,' Инструкция','active').href='/docs#steam';return
 }

 }
 const menu=action(aside,'Разделы',()=>{
   menu.setAttribute('aria-expanded',String(aside.classList.toggle('expanded')))
 },'section-menu')
 for(const [k,title] of Object.entries(tabs)){
   const a=el('a',list,title);a.href=route+'?section='+k;a.dataset.key=k;a.onclick=e=>{e.preventDefault();draw(k)}
 }
 Desk.bind({layout,tabs,data,settings,draw})
 const filter=sidebar(aside,list,tabs,draw,data,prefs)
 if(!data.demo)controlCenter11(layout,data,draw)
 const search=aside.querySelector('input')
 const shortcut=document.onkeydown
 document.onkeydown=e=>{
   if(!aside.isConnected)return
   const k=e.code
   if((e.ctrlKey||e.metaKey)&&k==='KeyS'&&settings.has(tab)){
     e.preventDefault()
     const review=body.querySelector('.wizard06 .dock:not([hidden]) button.primary')
     if(review)review.click()
     else persist()
   }else if(k==='Escape'){aside.classList.remove('expanded');menu.setAttribute('aria-expanded','false');search.value='';search.dispatchEvent(new Event('input'))}
   else shortcut?.(e)
 }
 window.onbeforeunload=e=>{if(layout.isConnected&&(dirty||saving||!bar.hidden)){e.preventDefault();e.returnValue=''}}
 draw(tab)
}
