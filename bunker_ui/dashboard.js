let tab='overview'
function dashboard(data){
 activeGuild=data.gid
 page('Управление сервером',data.guild)
 main.classList.add('console5','workbench')
 const layout=el('div',main,'','layout'),aside=el('aside',layout),list=el('div',aside),body=el('article',layout)
 const tabs={overview:'Обзор',...hubTabs,builder:'Конструктор',modules:'Модули',setup:'Быстрый старт',xp:'Опыт и уровни',rates:'Награды за сборы',rooms:'Приватные комнаты',greetings:'Приветствия',structure:'Каналы Discord',roleEdit:'Роли Discord',overwrites:'Права каналов',logging:'События журнала',intake:'Анкета кандидата',alerts:'Тревоги и вайпы',clan:'Клан и набор',roles:'Привязки ролей',matrix:'Матрица полномочий',channels:'Привязки каналов',cats:'Категории',support:'Поддержка',moderation:'Модерация',rights:'Права модераторов',voice:'Голосовые награды',steam:'Steam',logmode:'Журнал',diagnostics:'Диагностика',map:'Карта Rust',calc:'Калькуляторы',analytics:'Аналитика',people:'Сводка состава',leave:'Отпуска',interviews:'Собеседования',rules:'Автоматизации',rights57:'Доступ к панели',history:'Действия штаба',public:'Страница клана',look:'Внешний вид',copies:'Снимки настроек'}
 const prefs=preferences5(data.gid)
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
 const reset=action(bar,'Отменить всё',()=>{
   draft=structuredClone(data.config);draw(tab);update()
 })
 const save=action(bar,'Сохранить',persist,'primary')
 function update(){
   const keys=Object.keys(sections())
   bar.hidden=!keys.length
   note.textContent='Изменено разделов · '+keys.length
   for(const a of list.querySelectorAll('a'))a.classList.toggle('edited',keys.includes(a.dataset.key)||(a.dataset.key==='roles'&&keys.includes('bindings')))
 }
 async function persist(){
   if(bar.hidden||saving)return
   if(!body.querySelector('form')?.reportValidity())return
   const payload=sections()
   if((payload.bindings||payload.matrix)&&!confirm('Применить изменения прав на сервере «'+data.guild+'»? Доступ участников будет пересчитан сразу.'))return
   saving=true;layout.inert=true;reset.disabled=save.disabled=true;save.textContent='Сохранение…'
   try{
     const next=await api('save',{rev:data.rev,version:data.version,sections:payload})
     if(next.gid!==activeGuild)throw Error('409')
     const y=scrollY,top=aside.scrollTop
     dashboard(next);window.scrollTo(0,y);main.querySelector('aside').scrollTop=top
     toast(data.demo?'Сохранено в демо':'Настройки сохранены')
   }catch(e){
     note.textContent=({'409':'Настройки изменились. Обновите страницу для сверки.','403':'Недостаточно прав','401':'Сессия истекла','503':'Бот недоступен'})[e.message]||e.message
   }finally{saving=false;layout.inert=false;reset.disabled=save.disabled=false;save.textContent='Сохранить'}
 }
 const requested=new URLSearchParams(location.search).get('section')
 if(Object.hasOwn(tabs,requested))tab=requested
 function draw(key){
   if(saving||!Object.hasOwn(tabs,key))return
   const oldForm=body.querySelector('form')
   if(oldForm&&settings.has(tab)&&key!==tab&&!oldForm.reportValidity())return
   if(dirty&&!confirm('Отменить несохранённые изменения в текущем разделе?'))return
   if(!settings.has(key)&&Object.keys(sections()).length){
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
   form.onsubmit=e=>e.preventDefault()
   form.addEventListener('revision',e=>{dirty=false;if(e.detail!==undefined)data.rev=e.detail})
   form.addEventListener('draft',()=>dirty=true)
   form.addEventListener('clean',()=>dirty=false)
   if(oldForm)window.scrollTo(0,0)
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
     discordPage(form,key,data).catch(e=>{if(form.isConnected)el('p',form,actionError(e),'warn')});return
   }
   const note=t=>el('p',form,t)
   if(['map','calc','analytics','people','leave','interviews','rules','rights57','history','public','look','copies'].includes(key)){
 form.oninput=null
 form.addEventListener('draft',()=>dirty=true)
 form.addEventListener('revision',()=>dirty=false)
 form.onsubmit=e=>e.preventDefault()

 studio57(form,key==='rights57'?'rights':key,data.gid).catch(trouble);return
 }
 if(key in hubTabs){form.oninput=e=>{if(e.target.type!=='search'&&key!=='roster')dirty=true};if(key==='clanprofile')form.addEventListener('revision',()=>dirty=false);hub(form,key).catch(trouble);return}
 if(key==='overview'){command(form,data,draw,prefs);return}
 if(key==='builder'){form.oninput=()=>dirty=true;builder(form,data,()=>dirty=false);return}

   if(key==='diagnostics'){
 note('Сообщество · '+(data.community?'включено':'выключено')+' / Администратор · '+(data.administrator?'есть':'нет'))
 const btn=el('button',form,'Запустить проверку');btn.type='button'
 btn.onclick=async()=>{btn.disabled=true;try{const rows=await api('diagnostics',{rev:data.rev})
 const pass=rows.filter(t=>t.startsWith('✅')).length,fail=rows.filter(t=>t.startsWith('❌')).length
 note('Успешно · '+pass+' / Проблем · '+fail)
 for(const t of rows)note(t)
 do57(form,'Скачать отчёт',()=>download57('BUNKER-check.txt',rows.join('\n')))
 action(form,'Роли',()=>draw('roles'));action(form,'Каналы',()=>draw('channels'))
 el('a',form,'Поддержка','button').href='/inbox'}catch(e){trouble(e)}}
 return
 }
 if(key==='steam'){
 note(data.steam?'Ключ сохранён. Для проверки используйте /settings → Steam.':'Ключ не подключён. Доступна ручная проверка.')
 const btn=el('button',form,'Подключить или заменить');btn.type='button'
 btn.onclick=()=>api('steam',{}).then(r=>location.assign(r.url)).catch(trouble)
 el('a',form,' Инструкция','active').href='/docs#steam';return
 }

 }
 const menu=action(aside,'Разделы',()=>{
   menu.setAttribute('aria-expanded',String(aside.classList.toggle('expanded')))
 },'section-menu')
 for(const [k,title] of Object.entries(tabs)){
   const a=el('a',list,title);a.href=route+'?section='+k;a.dataset.key=k;a.onclick=e=>{e.preventDefault();draw(k)}
 }
 const filter=sidebar(aside,list,tabs,draw,data,prefs)
 const search=aside.querySelector('input')
 const shortcut=document.onkeydown
 document.onkeydown=e=>{
   if(!aside.isConnected)return
   const k=e.code
   if((e.ctrlKey||e.metaKey)&&k==='KeyK'){
     e.preventDefault();aside.classList.add('expanded');menu.setAttribute('aria-expanded','true');search.focus();search.select()
   }else if((e.ctrlKey||e.metaKey)&&k==='KeyS'&&settings.has(tab)){
     e.preventDefault();persist()
   }else if(k==='Escape'){aside.classList.remove('expanded');menu.setAttribute('aria-expanded','false');search.value='';search.oninput()}
   else shortcut(e)
 }
 window.onbeforeunload=e=>{if(layout.isConnected&&(dirty||!bar.hidden)){e.preventDefault();e.returnValue=''}}
 draw(tab)
}
