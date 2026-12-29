/* Tournament controls use the same persistent bracket as Discord. */
async function arenaPanel(root, draw){
 const gid=activeGuild
 const live=()=>root.isConnected&&gid===activeGuild
 let data=await api('tournaments',{}),pending=false,timer,serial=0
 if(!live()||data.gid!==gid)return
 const when=t=>new Date(t*1000).toLocaleString('ru',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})
 const timeInput=t=>new Date(t-new Date(t).getTimezoneOffset()*60000).toISOString().slice(0,16)
 function button(box,label,fn,cls=''){
   const b=action(box,label,()=>Desk.run(b,fn),cls)
   return b
 }
 function card(parent,label){
   const box=el('section',parent,'','cup-card')
   if(label)el('h4',box,label)
   return box
 }
 function message(parent,text,cls=''){
   const box=el('p',parent,text,'cup-note '+cls)
   box.setAttribute('role','status')
 }
 function schedule(){
   clearTimeout(timer)
   if(live()&&(data.current||data.pending.length))timer=setTimeout(async()=>{
     if(!live())return
     if(!document.hidden&&!pending&&!document.querySelector('dialog[open]')){
       try{await refresh(false)}catch{root.querySelector('.cup-refresh')?.setAttribute('data-error','true')}
     }
     schedule()
   },15000)
 }
 async function refresh(force=true){
   const n=++serial
   const next=await api('tournaments',{})
   if(!live()||n!==serial||next.gid!==gid||pending)return
   if(!force&&document.querySelector('dialog[open]'))return
   if(force||JSON.stringify(next)!==JSON.stringify(data)){
     data=next
     render()
   }
 }
 async function save(op,value={},question='',view=null){
   if(!live()||pending||(question&&!confirm(question)))return
   pending=true
   ++serial
   const c=data.current
   try{
     const next=await api('tournaments',{op,id:c?.id??null,revision:data.revision,tierRevision:data.tierRevision,value})
     if(!live()||next.gid!==gid)return
     data=next
     view?.close(true)
     render()
     Desk.toast(op==='create'?'Регистрация запланирована. Карточка появится в Discord.':'Изменения сохранены')
   }catch(e){
     if(e.status===409){
       view?.close(true)
       pending=false
       await refresh()
       Desk.failure(e)
       return
     }
     throw e
   }finally{pending=false}
 }
 function editor(c){
   const view=Desk.drawer(c?'Настройки турнира':'Создать турнир')
   const box=el('form',view.box,'','cup-form')
   const fields={}
   function input(k,label,value,opts={}){
     const row=el('label',box,label)
     const f=el(opts.options?'select':'input',row)
     if(opts.options)for(const [v,title] of opts.options)f.add(new Option(title,v))
     else Object.assign(f,opts)
     f.name=k;f.required=true;f.value=value;fields[k]=f
   }
   if(!c){
     input('name','Название','',{maxLength:40,placeholder:'Например, BUNKER CUP'})
     input('start','Начало по вашему времени',timeInput(Date.now()+3600000),{type:'datetime-local'})
     input('info','Правила или приз','',{maxLength:100,placeholder:'До двух побед'})
     input('delay','Пауза между записями, секунд',30,{type:'number',min:30,max:3600})
   }
   const fixed=c&&c.phase!=='open'
   input('teamSize','Формат',c?.teamSize??1,{options:[1,2,3,5].map(n=>[n,n+'×'+n])})
   fields.teamSize.disabled=!!fixed||!!(c&&Object.keys(c.players).length)
   if(!c)input('size','Игроков или команд · от 2 до 16',16,{type:'number',min:2,max:16})
   const limit=el('p',box,'','cup-note')
   input('bestOf','Серия',c?.bestOf??1,{options:[[1,'BO1 · одна игра'],[3,'BO3 · до двух побед'],[5,'BO5 · до трёх побед']]})
   input('checkin','Готовность за 10 минут до старта',c?.checkin?'yes':'no',{options:[['no','По желанию'],['yes','Обязательна для участия']]})
   input('captainTeams','Составы',c?.captainTeams?'yes':'no',{options:[['no','Случайное распределение'],['yes','Капитаны и подтверждение приглашений']]})
   input('bronzeEnabled','Матч за третье место',c?.bronzeEnabled?'yes':'no',{options:[['no','Нет'],['yes','Да, если есть два проигравших полуфиналиста']]})
   input('reserve','Дополнительных мест в резерве',c?.reserve??0,{type:'number',min:0,max:10})
   const hosts=Object.entries(data.members).map(([id,n])=>[id,n+' · '+id])
   if(!data.members[data.selfId])hosts.unshift([data.selfId,'Я'])
   input('host','Ведущий',data.members[c?.host]?c.host:data.selfId,{options:hosts})
   input('mode','Голосовые комнаты',c?.mode||'pair',{options:[['personal','Личная для каждого игрока'],['pair','Одна на текущий матч']]})
   function describe(){
     const n=Number(fields.teamSize.value),count=c?.size||fields.size.valueAsNumber||0
     limit.textContent=n===1?'До '+count+' игроков.':'До '+count+' команд по '+n+' игроков. Полные капитанские составы (если включены) получают приоритет; остальные игроки распределяются случайно.'
     fields.mode.disabled=!!fixed||n>1
     fields.mode.parentElement.hidden=n>1
     fields.captainTeams.disabled=!!fixed||n===1||!!(c&&Object.keys(c.players).length)
     if(n===1)fields.captainTeams.value='no'
     fields.bronzeEnabled.disabled=!!fixed||count<4
     if(count<4)fields.bronzeEnabled.value='no'
   }
   fields.teamSize.onchange=describe
   if(fields.size)fields.size.oninput=describe
   describe()
   const judges=el('div',box,'','cup-judges')
   const picked=new Set(c?.judges||[])
   function judgeList(){
     judges.replaceChildren()
     const sel=el('select',judges)
     sel.setAttribute('aria-label','Добавить судью')
     sel.add(new Option('Добавить судью · '+picked.size+' / 8',''))
     for(const [id,n] of hosts)if(!picked.has(id)&&id!==fields.host.value)sel.add(new Option(n,id))
     sel.disabled=picked.size>=8
     sel.onchange=()=>{if(sel.value)picked.add(sel.value);judgeList()}
     for(const id of picked){
       const rm=el('button',judges,(data.members[id]||id)+' ×')
       rm.type='button';rm.onclick=()=>{picked.delete(id);judgeList()}
     }
   }
   fields.host.onchange=()=>{picked.delete(fields.host.value);judgeList()}
   judgeList()
   const prize=el('details',box,'','cup-prizes')
   el('summary',prize,'Призы каждому победителю')
   for(const [k,n] of [['bp','BP'],['xp','XP'],['scrap','Скрап']]){
     input(k,n,c?.rewards[k]??0,{type:'number',min:0,max:1000})
     prize.append(fields[k].parentElement)
     fields[k].oninvalid=()=>{prize.open=true}
   }
   for(const k of ['bestOf','reserve','checkin','bp','xp','scrap'])fields[k].disabled=!!fixed
   input('cleanup','Через сколько минут удалить комнаты после финала',c?.cleanup??5,{type:'number',min:0,max:30})
   message(box,'Ведущий и судьи могут заходить во все комнаты и записывать результаты. Титулы остаются у всех победителей. Резерв пополняет состав по порядку регистрации до жеребьёвки.')
   const submit=el('button',box,c?'Сохранить настройки':'Открыть регистрацию','primary')
   submit.type='submit'
   box.onsubmit=e=>{
     e.preventDefault()
     const values=Object.fromEntries(Object.entries(fields).map(([k,f])=>[k,f.type==='number'?f.valueAsNumber:f.value]))
     values.judges=Array.from(picked)
     values.teamSize=Number(values.teamSize)
     values.bestOf=Number(values.bestOf)
     values.checkin=values.checkin==='yes'
     values.captainTeams=values.captainTeams==='yes'
     values.bronzeEnabled=values.bronzeEnabled==='yes'
     values.matchRooms=true
     values.rewards={bp:values.bp,xp:values.xp,scrap:values.scrap}
     for(const k of Object.keys(values.rewards))delete values[k]
     if(!c)values.start=Date.parse(values.start)/1000
     Desk.run(submit,()=>save(c?'settings':'create',values,'',view))
   }
 }
 function decide(c,a,j,pair){
   const bronze=a===c.rounds.length-1
   const view=Desk.dialog(bronze?'Матч за третье место':'Раунд '+(a+1)+' · Матч '+(j+1))
   const final=a===c.rounds.length-2
   const score=c.scores[a+'.'+j]||{}
   if(c.bestOf>1)message(view.box,'BO'+c.bestOf+' · Счёт '+pair.map(u=>score[u]||0).join(':')+'. Укажите победителя одной игры. Техническое поражение завершает серию.')
   else message(view.box,final?'Финал. Титул и приз выдаются после завершения всех обязательных матчей.':'Выберите победителя или назначьте техническое поражение.')
   for(const u of pair){
     const row=card(view.box,c.labels[u])
     const last=final&&(score[u]||0)+1>c.bestOf/2
     if(c.teams[u])message(row,c.teams[u].map(id=>c.players[id]).join(', '))
     const value={round:a,slot:j,player:u}
     button(row,c.bestOf>1?'Победа в игре':'Победа',()=>save('win',value,'Победитель игры — '+c.labels[u]+'?'+(last?' Подтвердить результат финала?':''),view),'primary')
     button(row,'Дисквалификация',()=>save('disqualify',value,'Дисквалифицировать '+c.labels[u]+'? Победит '+c.labels[pair.find(p=>p!==u)]+'.',view),'cup-danger')
   }
 }
 function bracket(box,c,editable){
   const groups=el('div',box,'','cup-bracket')
   groups.tabIndex=0
   groups.setAttribute('aria-label','Турнирная сетка')
   const first=c.rounds[0]||[]
   const byes=first.reduce((n,u,i)=>n+(i%2===0&&Boolean(u)!==Boolean(first[i+1])?1:0),0)
   if(byes)message(box,'Автопроходов · '+byes+'  /  они зафиксированы жеребьёвкой и не создают матч или голосовую комнату.')
   c.rounds.forEach((row,a)=>{
     const col=el('div',groups,'','cup-column')
     el('b',col,({16:'1/8 финала',8:'Четвертьфинал',4:'Полуфинал',2:'Финал',1:'Чемпион'})[row.length])
     const slots=el('div',col,'','cup-slots')
     if(row.length===1){el('div',slots,c.labels[row[0]]||'Ожидаем финал','cup-winner');return}
     for(let j=0;j<row.length/2;j++){
       const pair=row.slice(j*2,j*2+2),winner=c.rounds[a+1][j]
       const clickable=editable&&!winner&&pair.every(Boolean)&&!c.paused
       const item=clickable?button(slots,'',()=>decide(c,a,j,pair),'cup-match'):el('div',slots,'','cup-match')
       el('small',item,'Матч '+(a+1)+'.'+(j+1)+(clickable?' · Результат ↗':''))
       for(const u of pair){
         const name=c.labels[u]
           ? c.labels[u]+(c.teams[u]?' · '+c.teams[u].map(id=>c.players[id]).join(', '):'')
           : (a===0?'Автопроход':'Ожидание')
         const dq=u&&c.dq[a+'.'+j]===u
         el('span',item,(u&&winner===u?'✓ ':'')+name+(u&&c.bestOf>1?' · '+(c.scores[a+'.'+j]?.[u]||0):'')+(dq?' · Дискв.':''),winner&&winner===u?'cup-ok':'')
       }
     }
   })
   if(c.bronzePair?.length){
     const a=c.rounds.length-1,pair=c.bronzePair
     const round=el('div',box,'','cup-bronze')
     el('b',round,'🥉 Матч за третье место')
     const item=editable&&!c.bronzeWinner&&!c.paused
       ?button(round,'',()=>decide(c,a,0,pair),'cup-match'):el('div',round,'','cup-match')
     for(const u of pair)el('span',item,(u===c.bronzeWinner?'✓ ':'')+c.labels[u]+(c.bestOf>1?' · '+(c.scores[a+'.0']?.[u]||0):''),u===c.bronzeWinner?'cup-ok':'')
   }
 }
 function spectatorControls(box,c){
   const row=el('div',box,'','cup-toolbar')
   if(c.spectatorKey){
     const url=new URL('/spectator',location.origin)
     url.search=new URLSearchParams({g:gid,cup:c.id,key:c.spectatorKey})
     const link=el('a',row,'Сетка для зрителей ↗','button')
     link.href=url.href;link.target='_blank';link.rel='noopener noreferrer'
     button(row,'Отозвать ссылку',()=>save('spectator',{cup:c.id,enabled:false},'Старая ссылка перестанет открываться. Отозвать?'))
   }else button(row,'Открыть доступ зрителям',()=>save('spectator',{cup:c.id,enabled:true},'Создать публичную ссылку? Любой обладатель ссылки увидит название турнира, сетку, имена команд/игроков и результаты.'))
 }
 function editTiers(){
   const view=Desk.drawer('Пороги постоянных титулов')
   message(view.box,'Изменения применяются к этому серверу. Полученные роли не отзываются, призы повторно не начисляются. При снижении порога бот проверит ранее выданные титулы.')
   const form=el('form',view.box,'','cup-form')
   const fields={}
   for(const [key,threshold] of Object.entries(data.tierThresholds)){
     const row=el('label',form,data.tiers[threshold][0])
     const input=el('input',row)
     Object.assign(input,{type:'number',min:2,max:1000,step:1,required:true,value:threshold})
     fields[key]=input
   }
   const submit=el('button',form,'Сохранить пороги','primary');submit.type='submit'
   form.onsubmit=e=>{e.preventDefault();Desk.run(submit,()=>save('tiers',Object.fromEntries(Object.entries(fields).map(([k,f])=>[k,f.valueAsNumber])),'Применить новые пороги без снятия заработанных ролей?',view))}
 }
 function render(){
   const c=data.current
   root.replaceChildren()
   const box=el('div',root,'','arena-panel')
   const top=el('div',box,'','cup-toolbar')
   const active=c&&['open','preparing','live'].includes(c.phase)
   const cleaning=c&&!active&&!c.cleaned&&!!c.cleanupAt
   if(!active&&!cleaning&&!data.problem)button(top,'Создать турнир',()=>editor(null),'primary')
   if(active&&data.enabled)button(top,'Настройки',()=>editor(c))
   if(data.enabled)button(top,'Пороги титулов',editTiers)
   button(top,'Обновить',()=>refresh(),'cup-refresh')
   if(data.problem){
     message(box,data.problem,'cup-warning')
     button(top,'Проверить модули',()=>draw('modules'))
   }
   if(data.creating)message(box,'Проверьте в Discord объект «'+data.creating+'». Если он создан, но бот не получил ID, проверьте его вручную перед повтором.','cup-warning')
   if(data.awardError)message(box,data.awardError,'cup-warning')
   if(!c){
     const start=card(box,'Турниры · 1×1, 2×2, 3×3 и 5×5')
     el('p',start,'От 2 до 16 игроков или команд. Серию можно играть до одной, двух или трёх побед. Бот объявит регистрацию в Discord, проведёт жеребьёвку и создаст закрытые комнаты.')
     message(start,'У победителя останется титул «'+data.title+'».')
   }else{
     const header=card(box,'')
     header.classList.add('cup-banner')
     el('small',header,'№ '+c.id+'  /  '+(c.paused?'Пауза':c.status)+'  /  '+when(c.start))
     el('h4',header,c.name)
     el('p',header,c.teamSize+'×'+c.teamSize+' · BO'+c.bestOf+' · '+c.info)
     if(c.bronzeEnabled)message(header,'Матч за третье место включён.')
     if(c.captainTeams&&c.phase==='open')message(header,'Капитаны формируют команды в Discord через «Моя команда».')
     spectatorControls(header,c)
     if(c.checkin)message(header,'Подтверждение готовности обязательно за 10 минут до старта.')
     if(Object.values(c.rewards).some(Boolean))message(header,'Приз каждому победителю · '+c.rewards.bp+' BP · '+c.rewards.xp+' XP · '+c.rewards.scrap+' скрапа')
     if(c.judges.length)message(header,'Судьи · '+c.judges.map(id=>data.members[id]||id).join(', '))
     const stats=el('div',header,'','cup-stats')
     for(const [title,value] of [['В составе',Object.keys(c.players).length+' / '+c.capacity+(c.reserve?' + '+c.reserve:'')],['Готовы',c.ready.length],['Результатов',c.history.length],['Комнаты',c.teamSize>1?(c.roomPolicy==='match'?'По матчам':'Командные'):c.mode==='personal'?'Личные':'По матчам']]){
       const block=el('div',stats)
       el('small',block,title);el('b',block,value)
     }
     if(c.host)el('p',header,'Ведущий · '+(data.members[c.host]||c.host))
     if(c.phase==='done'){
       const win=c.rounds.at(-1)[0]
       message(header,'Чемпион — '+c.labels[win]+(c.teams[win]?' · '+c.teams[win].map(u=>c.players[u]).join(', '):'')+(c.champions.some(u=>data.pending.includes(u))?' · Выдача титула ожидается':c.managed&&data.titleId?' · '+data.title:''),'cup-ok')
     }
     if(cleaning)message(header,'Удаление временных каналов · '+when(c.cleanupAt))
     if(c.fault||c.step)message(header,c.fault||c.step,c.fault?'cup-warning':'')
     const tools=el('div',header,'','cup-toolbar')
     if(c.phase==='live'){
       button(tools,c.paused?'Продолжить':'Пауза',()=>save(c.paused?'resume':'pause'))
       if(c.history.length)button(tools,'Отменить последний результат',()=>save('revert',{},'Отменить последний результат игры?'))
     }
     if(c.managed&&(active||cleaning||data.pending.length||data.titleId))button(tools,'Восстановить',()=>save('repair',{},data.creating?'Проверили объект «'+data.creating+'» в Discord? Подтвердите повтор создания, если дубликата не будет.':'Проверить комнаты и повторно выдать недостающие титулы победителям?'))
     if(c.uncertain&&data.enabled)button(tools,'Повторить публикацию',()=>save('retry_post',{},'Убедитесь, что сообщения в канале нет. Разрешить повторную отправку?'))
     if(active)button(tools,'Отменить турнир',()=>save('abort',{},'Отменить «'+c.name+'» ('+Object.keys(c.players).length+' участников) и удалить временные каналы и роль?'),'cup-danger')
     if(c.rounds.length){
       const grid=card(box,'Сетка')
       if(c.phase==='live')message(grid,c.paused?'Для записи результатов возобновите турнир.':'Нажмите на матч, чтобы указать победителя или техническое поражение.')
       bracket(grid,c,c.phase==='live'&&data.enabled)
     }
     const roster=card(box,'Участники')
     if(!Object.keys(c.players).length)message(roster,'Пока никто не записался. Участники регистрируются в канале «турниры».')
     const teamById=new Map(Object.entries(c.teams).flatMap(([k,ids])=>ids.map(id=>[id,k])))
     const draftById=new Map(Object.entries(c.draftTeams||{}).flatMap(([k,ids])=>ids.map(id=>[id,k])))
     for(const [i,u] of c.order.entries()){
       const name=c.players[u],key=teamById.get(u)
       const row=el('div',roster,'','cup-line')
       el('span',row,(key?c.labels[key]+' · ':c.phase==='open'&&draftById.has(u)?'Команда '+c.players[draftById.get(u)]+' · ':'')+name+(c.substitutes.includes(u)?' · Из резерва':''))
       el('small',row,c.absent.includes(u)?'Покинул сервер':c.phase==='open'?(i>=c.capacity?'Резерв':'В составе')+(c.ready.includes(u)?' · Готов':''):c.reserves.includes(u)?'Запасной':c.rounds[0]&&!c.rounds[0].includes(key||u)?'Не стартовал':'')
     }
     const links=Object.entries(c.resources).filter(([key])=>key!=='category')
     if(links.length){
       const list=card(box,'Каналы Discord')
       const container=el('div',list,'','cup-toolbar')
       for(const [key,cid] of links){
         const title=({info:'Информация',chat:'Общение',wait:'Ожидание',judges:'Судейская'})[key]||c.labels[key.slice(1)]||'Матч '+key.slice(1).split('-').map(x=>Number(x)+1).join('.')
         const a=el('a',container,title+' ↗','button')
         a.href='https://discord.com/channels/'+gid+'/'+cid;a.target='_blank';a.rel='noopener'
       }
     }
   }
   if(data.winners.length){
     const hall=card(box,'Зал славы')
     message(hall,'Постоянные титулы · 1 — '+data.title+' · '+Object.entries(data.tiers).map(([n,[title]])=>n+' — '+title).join(' · '))
     data.winners.forEach((w,i)=>{
       const row=el('div',hall,'','cup-line')
       el('b',row,(i+1)+'. '+w.name)
       const rank=Object.entries(data.tiers).filter(([n])=>w.managedWins>=Number(n)).at(-1)
       el('span',row,'Побед · '+w.wins+(rank?' · '+rank[1][0]:''),'cup-ok')
     })
   }
   const archive=card(box,'Архив')
   if(!data.history.length)message(archive,'После создания следующего турнира здесь появится история предыдущего.')
   for(const t of data.history){
     const row=el('details',archive)
     el('summary',row,t.name+' · '+when(t.start)+' · '+t.status)
     spectatorControls(row,t)
     for(const [key,team] of Object.entries(t.teams))message(row,t.labels[key]+' · '+team.map(u=>t.players[u]).join(', '))
     if(t.rounds.length)bracket(row,t,false)
     else el('p',row,t.info)
   }
   schedule()
 }
 render()
}

/* Deliberately separate viewer: no private endpoints, management controls or Discord links. */
async function spectatorPage(){
 const query=new URLSearchParams(location.search)
 const endpoint='/api/spectator?'+new URLSearchParams({g:query.get('g')||'',cup:query.get('cup')||'',key:query.get('key')||''})
 page('ТУРНИРНАЯ АРЕНА','Сетка для зрителей')
 const body=el('section',main,'','arena-panel spectator-panel')
 const status=el('p',body,'Загрузка…','cup-note')
 const grid=el('div',body,'','spectator-grid')
 const refresh=async()=>{
   if(!body.isConnected)return
   if(!document.hidden){
     try{
       const response=await fetch(endpoint,{credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(10000)})
       if(!response.ok){grid.replaceChildren();status.textContent='Ссылка недоступна или отозвана.';if(response.status===404)return;throw Error('Нет связи')}
       const c=await response.json()
       const phases={open:'Регистрация',preparing:'Подготовка',live:'Идёт',done:'Завершён',short:'Недостаточно игроков',cancelled:'Отменён'}
       status.textContent=(c.paused?'Пауза':phases[c.phase])+' · '+c.teamSize+'×'+c.teamSize+' · BO'+c.bestOf+' · '+c.count+' игроков · '+new Date(c.start*1000).toLocaleString('ru')
       grid.replaceChildren()
       el('h3',grid,c.name)
       const bracket=el('div',grid,'','cup-bracket');bracket.tabIndex=0;bracket.setAttribute('aria-label','Сетка турнира')
       const match=(parent,pair,winner,a,j)=>{
         const item=el('div',parent,'','cup-match')
         for(const u of pair)el('span',item,(u&&winner===u?'✓ ':'')+(c.labels[u]||'Ожидание')+(u&&c.bestOf>1?' · '+(c.scores[a+'.'+j]?.[u]||0):''),u&&u===winner?'cup-ok':'')
       }
       c.rounds.forEach((row,a)=>{
         const col=el('div',bracket,'','cup-column')
         el('b',col,({16:'1/8 финала',8:'Четвертьфинал',4:'Полуфинал',2:'Финал',1:'Чемпион'})[row.length]||'Раунд')
         const slots=el('div',col,'','cup-slots')
         if(row.length===1){el('div',slots,c.labels[row[0]]||'Ожидание','cup-winner');return}
         for(let j=0;j<row.length/2;j++)match(slots,row.slice(j*2,j*2+2),c.rounds[a+1][j],a,j)
       })
       if(!c.rounds.length)el('p',grid,'Сетка появится после регистрации.')
       if(c.bronzePair?.length){const bronze=el('div',grid,'','cup-bronze');el('b',bronze,'🥉 Матч за третье место');match(bronze,c.bronzePair,c.bronzeWinner,c.rounds.length-1,0)}
     }catch{status.textContent='Нет связи. Повтор через 15 секунд.'}
   }
   if(body.isConnected)setTimeout(refresh,15000)
 }
 refresh()
}
