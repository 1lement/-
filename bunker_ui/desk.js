/* Shared interactions. Never store guild data or drafts outside the current view. */
const Desk=(()=>{
 const reduced=()=>document.body.classList.contains('still57')||matchMedia('(prefers-reduced-motion: reduce)').matches
 let panel=null,serial=0
 function dialog(title,kind='drawer'){
   const host=el('dialog',document.body,'','glass '+kind)
   host.setAttribute('aria-label',title)
   const head=el('div',host,'','dialog-head')
   el('h3',head,title)
   const box=el('div',host,'','dialog-content')
   const origin=document.activeElement,top=scrollY
   let dirty=false,closing=false
   const setDirty=v=>{dirty=v;host.dataset.dirty=String(v)}
   function close(force=false){
     if(closing)return
     if(!force&&(host.querySelector('[aria-busy=true]')||dirty&&!confirm('Закрыть без сохранения изменений?')))return
     closing=true;setDirty(false)
     host.close();host.remove()
     if(origin?.isConnected){origin.focus({preventScroll:true});window.scrollTo({top,behavior:'instant'})}
   }
   const exit=action(head,'×',()=>close(),'dismiss')
   exit.setAttribute('aria-label','Закрыть')
   host.oncancel=e=>{e.preventDefault();close()}
   host.onclick=e=>{if(e.target===host){const r=host.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()}}
   host.showModal()
   return {host,box,close,setDirty}
 }
 function drawer(title){
   const view=dialog(title)
   view.box.addEventListener('input',()=>view.setDirty(true))
   return view
 }
 function message(err){
   const m=String(err?.message||err||'')
   if(err?.name==='TimeoutError'||err?.name==='AbortError')return 'Сервер не ответил вовремя. Проверьте результат перед повтором.'
   if(/failed to fetch|networkerror|load failed/i.test(m))return 'Нет связи с сервером. Проверьте интернет.'
   return ({400:'Проверьте заполненные поля.',401:'Сессия истекла. Войдите через Discord.',403:'Недостаточно прав для этого действия.',404:'Объект больше недоступен.',409:'Данные изменились. Обновите раздел перед повтором.',429:'Слишком много запросов. Подождите немного.',500:'Ошибка сервера. Повторите позже.',502:'Нет ответа от сервера.',503:'Бот или Discord временно недоступен.',504:'Время ожидания ответа истекло.'})[m]||m||'Не удалось выполнить запрос.'
 }
 function toast(text,retry,failed=false){
   const host=document.querySelector('dialog[open]')||document.body
   let stack=host.querySelector('.toasts')
   if(!stack)stack=el('div',host,'','toasts')
   // Keep one current status and one error, not a stack of repeated notices.
   for(const item of [...stack.children]){
     if(item.classList.contains('fail')===failed)item.remove()
   }
   const t=el('div',stack,'','toast'+(failed?' fail':''))
   t.setAttribute('role',failed?'alert':'status')
   el('span',t,text)
   if(retry)action(t,'Повторить',()=>{t.remove();retry()})
   action(t,'×',()=>t.remove(),'dismiss').setAttribute('aria-label','Убрать уведомление')
   setTimeout(()=>t.remove(),retry?16000:4600)
 }
 function failure(e,retry){toast(message(e),retry,true)}
 async function run(btn,task){
   if(btn.disabled||btn.getAttribute('aria-busy')==='true')return
   btn.disabled=true;btn.setAttribute('aria-busy','true')
   try{return await task()}
   catch(e){if(btn.isConnected)failure(e,()=>{if(btn.isConnected)btn.click();else toast('Откройте раздел заново.')})}
   finally{btn.removeAttribute('aria-busy');btn.disabled=false}
 }
 function skeleton(root){
   const box=el('div',root,'','shimmer')
   box.setAttribute('role','status');box.setAttribute('aria-label','Загрузка')
   for(let i=0;i<3;i++)el('i',box)
   return box
 }
 function empty(root,title,hint,label,go,icon='ClipboardList'){
   const box=el('section',root,'','empty-state')
   box.innerHTML=symbol(icon)
   el('b',box,title);el('p',box,hint)
   if(label&&go)action(box,label,go)
   return box
 }
 function focusField(f){
   for(let p=f.parentElement;p;p=p.parentElement)if(p.tagName==='DETAILS')p.open=true
   f.focus({preventScroll:true})
   f.scrollIntoView({block:'center',behavior:reduced()?'instant':'smooth'})
 }
 function invalid(f,text){
   if(!f)return
   const s=f.validity||{}
   const msg=text||(s.valueMissing?'Заполните это поле.':s.badInput?'Введите число.':s.rangeUnderflow?'Минимум — '+f.min:s.rangeOverflow?'Максимум — '+f.max:s.stepMismatch?'Проверьте шаг значения.':s.typeMismatch?'Проверьте формат значения.':'Проверьте значение и формат поля.')
   if(!f.nextElementSibling?.classList.contains('field-error')){
     const hint=document.createElement('span')
     hint.id='field-error-'+(++serial);hint.className='field-error';hint.setAttribute('role','alert')
     f.after(hint);f.setAttribute('aria-invalid','true')
     const desc=f.getAttribute('aria-describedby')
     f.setAttribute('aria-describedby',hint.id)
     f.addEventListener('input',()=>{hint.remove();f.removeAttribute('aria-invalid');if(desc)f.setAttribute('aria-describedby',desc);else f.removeAttribute('aria-describedby')},{once:true})
   }
   f.nextElementSibling.textContent=msg
 }
 let first=null
 document.addEventListener('invalid',e=>{
   const f=e.target
   if(!f.matches('input,textarea,select'))return
   e.preventDefault();invalid(f)
   if(!first){first=f;queueMicrotask(()=>{if(first.isConnected)focusField(first);first=null})}
 },true)
 function valid(root){
   for(const f of root.querySelectorAll('input,select,textarea')){
     if(f.disabled)continue
     if(!f.checkValidity())return false
     if(f.required&&f.value&&!f.value.trim()){invalid(f,'Введите текст без одних пробелов.');focusField(f);return false}
   }
   return true
 }
 function preview(root,title){
   const card=el('section',root,'','live-card')
   el('small',card,title||'Предпросмотр Discord')
   const by=el('div',card,'','by5')
   const img=el('img',by);img.src='/ui/brand.svg';img.width=30;img.alt=''
   el('b',by,'BUNKER');el('small',by,'БОТ')
   return el('div',card,'','live-content')
 }
 function progress(root,count,total,label){
   const row=el('div',root,'','meter')
   el('small',row,label+' · '+(count??'—')+(total!=null?' / '+total:''))
   if(total>0&&count!=null){
     const bar=el('progress',row);bar.max=total;bar.value=Math.min(total,count);bar.setAttribute('aria-label',label)
   }
   return row
 }
 function radar(root,d,draw){
   const c=d.center
   if(!c)return
   const box=el('section',root,'','radar'),total=d.roster.length
   const dial=action(box,'',()=>{voice=!voice;render()},'scope')
   dial.innerHTML='<svg viewBox="0 0 128 128" aria-hidden="true"><g fill="none" stroke="currentColor"><circle cx="64" cy="64" r="59" stroke-dasharray="1 5.18" stroke-width="4"/><circle cx="64" cy="64" r="53"/><circle cx="64" cy="64" r="36"/><circle cx="64" cy="64" r="18"/><path d="M64 8v112M8 64h112" stroke-dasharray="2 4"/><circle class="arc" cx="64" cy="64" r="53" pathLength="100" stroke-width="4" transform="rotate(-90 64 64)"/></g></svg>'
   const count=el('strong',dial),text=el('div',box),label=el('b',text)
   let voice=c.online==null
   function render(){
     const n=voice?d.voice:c.online
     count.textContent=n??'—'
     dial.setAttribute('aria-label',voice?'Показать онлайн':'Показать голосовую активность')
     dial.title=dial.getAttribute('aria-label')
     dial.querySelector('.arc').setAttribute('stroke-dasharray',(total&&n!=null?Math.min(100,n/total*100):0)+' 100')
     label.textContent=(voice?'В голосовых':'В сети')+(n==null?' · нет данных':' из '+total)
   }
   render()
   el('small',text,'Онлайн '+(c.online??'недоступен')+'  ·  Голос '+d.voice)
   progress(text,c.alarms,c.active,'Антирейды среди сборов')
   action(text,'Явка и отряды →',()=>draw('reports'),'jump')
   root.prepend(box)
 }
 function draft(form,submit,reset,title='Сохранить'){
   form._dock?.abort()
   const ctl=form._dock=new AbortController(),opts={signal:ctl.signal}
   const dock=el('div',form,'','savebar dock form-dock')
   el('div',dock,'Есть несохранённые изменения')
   dock.hidden=true
   action(dock,'Сбросить',async()=>{
     try{await reset();form.dispatchEvent(new Event('clean'))}catch(err){failure(err)}
   })
   const save=action(dock,title,submit,'primary')
   form.addEventListener('input',e=>{if(e.target.type!=='search'){dock.hidden=false;form.dispatchEvent(new Event('draft'))}},opts)
   for(const event of ['clean','revision'])form.addEventListener(event,()=>dock.hidden=true,opts)
   form.addEventListener('submit',e=>{
     if(e.submitter)queueMicrotask(()=>{
       const btn=e.submitter
       if(!btn.disabled)return
       dock.inert=true;save.setAttribute('aria-busy','true')
       const watch=new MutationObserver(()=>{if(!btn.disabled){watch.disconnect();dock.inert=false;save.removeAttribute('aria-busy')}})
       watch.observe(btn,{attributes:true,attributeFilter:['disabled']})
     })
   },opts)
   return dock
 }
 function bind(config){panel=config}
 function palette(){
   if(document.querySelector('dialog[open]'))return
   const {box,close}=dialog('Поиск и команды','palette')
   const input=el('input',box);input.type='search';input.placeholder='Раздел, настройка, роль или действие'
   input.setAttribute('aria-label',input.placeholder);input.autocomplete='off'
   const results=el('div',box,'','results'),index=[]
   const add=(name,group,go,hints='')=>index.push({name,group,go,search:(name+' '+group+' '+hints).toLowerCase()})
   if(panel?.layout.isConnected){
     const {tabs,draw,data,layout}=panel
     const visit=(key,fn)=>()=>{
       if(tab!==key)draw(key)
       if(tab===key&&fn)fn(layout.querySelector('article>form'))
     }
     for(const [k,t] of Object.entries(tabs))add(t,'Раздел',visit(k),k+' '+Object.keys(data.config[k]||{}).join(' '))
     for(const [k,label] of Object.entries(data.wizard?.labels||{}))add(label,'Модули',visit('modules',form=>{
       const item=[...form.querySelectorAll('[data-module]')].find(x=>x.dataset.module===k)
       if(item)focusField(item)
     }),k)
     if(tabs.roles){
       for(const name of Object.keys(data.config.bindings||{}))add(name,'Роль BUNKER',visit('roles',form=>{
         const sel=form.querySelector('select');if(sel){sel.value=name;sel.dispatchEvent(new Event('input'))}
       }))
       for(const [id,title] of data.pools?.recognition||[])add(title,'Роль Discord · '+id,visit('roles',form=>{
         const row=Object.entries(data.config.bindings||{}).find(([,v])=>[v.primary,...v.extra].includes(id))
         const sel=form.querySelector('select')
         if(row&&sel){sel.value=row[0];sel.dispatchEvent(new Event('input'));focusField(sel)}
         else{const q=form.querySelector('input[type=search]');if(q){q.value=id;q.dispatchEvent(new Event('input'));focusField(q)}}
       }))
     }
     const tasks={
       setup:['Восстановить каналы','Пересобрать с нуля','Экспорт шаблона','Импорт шаблона'],
       builder:['Опубликовать объявление','Загрузить шаблон','Цвет эмбеда'],
       copies:['Создать снимок','Резервная копия','Импорт настроек','Экспорт настроек','Расписание копирования'],
       diagnostics:['Проверить и исправить','Запустить проверку'],schedule:['Добавить сбор','Экстренный сбор'],
       roleEdit:['Создать роль'],structure:['Создать канал'],rules:['Создать правило'],
       history:['Экспорт журнала','Найти ошибку'],theme:['Оформление Discord','Настроить кнопки'],
       roster:['Заметка владельца','Специализация участника'],intake:['Добавить вопрос'],
       wipe_center:['Изменить план','Назначить вайп','Задачи вайпа'],recruit:['Назначить собеседование','Принять заявку']
     }
     for(const [k,commands] of Object.entries(tasks))if(tabs[k])for(const name of commands){
       if(data.demo&&['setup','theme'].includes(k))continue
       add(name,tabs[k],visit(k,form=>{
         const btn=[...form.querySelectorAll('button,summary,h4')].find(x=>x.textContent.includes(name))
         if(btn)focusField(btn)
       }))
     }
     const labels={alarm:'Антирейд дома',create:'Создать сбор',formats:'Выбор сбора',newcup:'Создать турнир',cups:'Турниры',play:'Музыка',ai:'CORE',review:'Заявки',support:'Поддержка',vault9:'Сейф',journal:'Журнал',activity:'Активность',settings:'Настройки',refresh:'Обновить панели',setup:'Установка',backup:'Резервная копия',wipe:'Сброс',diag:'Диагностика',guest:'Гости',me:'Профиль',apply:'Заявка в клан',comms_lock:'Радиодисциплина',attendance:'Явка',moderation:'Модерация',warn:'Предупреждение',mute:'Мут',stop:'Завершить сбор',evarchive:'Архив сборов',leave:'Отпуск',vote:'Голосование',guests:'Гости','web.map':'Карта','web.analytics':'Аналитика','web.leave':'Отпуска','web.interviews':'Собеседования','web.people':'Участники'}
     if(tabs.matrix)for(const key of Object.keys(data.actions||{}))add((labels[key]?labels[key]+' · ':'')+key,'Полномочия',visit('matrix',form=>{
       const row=[...form.querySelectorAll('[data-action]')].find(x=>x.dataset.action===key)
       if(row){row.open=true;focusField(row.querySelector('summary'))}
     }))
     // Index actual labels from the same pure settings renderers, without writing or fetching.
     for(const key of panel.settings){
       if(!tabs[key]||['modules','setup','roles','matrix','cats','channels'].includes(key))continue
       const probe=document.createElement('form')
       try{settingsPage(probe,key,data,structuredClone(data.config),()=>{},()=>{},{})}
       catch{continue}
       for(const [i,label] of [...probe.querySelectorAll('label')].entries()){
         const name=(label.querySelector('b')?.textContent||label.firstChild?.textContent||'').trim()
         if(name)add(name,tabs[key],visit(key,form=>{
           const f=form.querySelectorAll('label')[i]?.querySelector('input,textarea,select')
           if(f)focusField(f)
         }))
       }
     }
     for(const key of ['cats','channels'])for(const [i,name] of Object.keys(data.config[key]||{}).entries())
       add(name,tabs[key],visit(key,form=>{const s=form.querySelectorAll('select')[i];if(s)focusField(s)}))
     for(const btn of layout.querySelectorAll('article form button:not(:disabled), article form summary')){
       if(!btn.textContent.trim()||btn.hidden)continue
       add(btn.textContent.trim(),'Действие · перейти',()=>focusField(btn))
     }
   }
   if(!panel?.layout.isConnected){
     for(const target of main.querySelectorAll('summary,button:not(:disabled),h2,h3')){
       const name=target.textContent.trim()
       if(name&&name.length<120&&!target.hidden)add(name,'На странице',()=>focusField(target))
     }
   }
   for(const a of document.querySelectorAll('.site-links a,.brand,#member a')){
     if(a.textContent.trim())add(a.textContent.trim(),'Портал',()=>a.click())
   }
   add('Зимнее оформление','Снег и гирлянда',()=>document.querySelector('.weather').click())
   let selected=0
   function render(){
     const words=input.value.toLowerCase().trim().split(/\s+/)
     const rows=index.filter(r=>words.every(w=>r.search.includes(w)))
     const query=input.value.toLowerCase().trim()
     if(query)rows.sort((a,b)=>Number(b.name.toLowerCase().startsWith(query))-Number(a.name.toLowerCase().startsWith(query)))
     results.replaceChildren();selected=0
     for(const r of rows.slice(0,60)){
       const btn=action(results,'',()=>{close(true);r.go()})
       el('span',btn,r.name);el('small',btn,r.group)
     }
     if(!rows.length)el('p',results,'Совпадений нет. Измените запрос.')
     else mark()
   }
   function mark(){
     ;[...results.children].forEach((n,i)=>n.classList.toggle('picked',i===selected))
     results.children[selected]?.scrollIntoView({block:'nearest'})
   }
   input.oninput=render
   input.onkeydown=e=>{
     const list=results.querySelectorAll('button')
     if(!list.length)return
     if(e.key==='Enter'){e.preventDefault();list[selected].click()}
     if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();selected=(selected+(e.key==='ArrowDown'?1:-1)+list.length)%list.length;mark()}
   }
   render();input.focus()
 }
 document.querySelector('.finder').onclick=palette
 document.addEventListener('keydown',e=>{
   if((e.ctrlKey||e.metaKey)&&e.code==='KeyK'){e.preventDefault();e.stopImmediatePropagation();palette()}
   if(document.querySelector('dialog[open]')&&(e.key==='Escape'||e.ctrlKey&&e.code==='KeyS')){e.stopImmediatePropagation();if(e.key!=='Escape')e.preventDefault()}
 },true)
 addEventListener('beforeunload',e=>{if(document.querySelector('dialog[data-dirty=true],.form-dock:not([hidden])')){e.preventDefault();e.returnValue=''}})
 return {draft,bind,dialog,drawer,toast,message,failure,skeleton,empty,run,invalid,valid,focusField,preview,progress,radar}
})()
