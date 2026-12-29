/* Personal area. All state belongs to this guild and this instance of the view. */
function playerProfile12(root,gid,initial){
 let data=initial, tab='overview', pending=false, palette, preview, filter='all', period=0
 const date=t=>t?new Date(t*1000).toLocaleDateString('ru-RU',{timeZone:'Europe/Moscow'}):'Нет даты'
 const stamp=t=>new Date(t*1000).toLocaleString('ru-RU',{timeZone:'Europe/Moscow',dateStyle:'short',timeStyle:'short'})
 const short=s=>s.split('-').reverse().join('.')
 const signed=n=>n>0?'+'+n:String(n)
 const icons=['bunker','map','alarm','profile','settings','vault','mic','raid','airdrop']
 const medals=['mic','contract','officer','raid','approved','map','airdrop','clan','rank','leader','wipe']
 function icon(node,key){
   const img=el('img',node,'','p12-icon')
   img.alt='';img.src='/ui/bnkr_'+key+'.png'
 }
 function line(node,cls=''){return el('div',node,'','p12-line '+cls)}
 function btn(node,label,fn,selected=false){
   const b=action(node,label,fn,selected?'p12-selected':'')
   if(typeof selected==='boolean')b.setAttribute('aria-pressed',String(selected))
   return b
 }
 function block(node,name,caption){
   const box=el('section',node,'','p12-box')
   el('h3',box,name)
   if(caption)el('p',box,caption)
   return box
 }
 function bar(node,n,max,label){
   const b=el('progress',node)
   b.max=Math.max(1,max);b.value=Math.max(0,Math.min(n,b.max));b.setAttribute('aria-label',label)
 }
 async function send(op,choice,success){
   if(pending||!root.isConnected)return
   pending=true;root.setAttribute('aria-busy','true')
   const d=data.player
   try{
     const fresh=await api('profile',op?{gid,op,choice:String(choice),rev:d.rev,today:d.today}:{gid})
     if(!root.isConnected)return
     if(!fresh.player)return profile(gid,fresh)
     data=fresh;preview=undefined
     draw()
     if(success)toast(success)
   }catch(e){
     if(!root.isConnected)return
     // A lost response could already have committed. Retry only the read.
     Desk.failure(e,()=>send())
     if([403,409].includes(e.status)&&op){
       pending=false
       return await send()
     }
   }finally{pending=false;root.removeAttribute('aria-busy')}
 }
 function jump(next){tab=next;preview=undefined;draw()}
 function hero(d,s){
   const style=d.skin
   const box=el('div',root,'','p12-hero p12-tone'+Math.floor(style/9)+' p12-frame-'+d.frame+' p12-bg'+style%9)
   const head=line(box,'p12-identity')
   face(head,data.name,d.avatar)
   const who=el('div',head,'','p12-who')
   el('small',who,'УР. '+d.level+'   /   '+d.titles[d.title])
   el('h3',who,data.name||data.guild)
   el('p',who,(data.roles||[]).join(' · ')||'Участник')
   el('p',who,d.joined?'В клане с '+date(d.joined):'Дата приёма в клан неизвестна')
   icon(head,icons[style%9])
   const status=line(box,'p12-xp')
   el('b',status,s.xp+' / '+d.nextXP+' XP')
   el('div',status,'До ур. '+(d.level+1)+' ещё '+Math.max(0,d.nextXP-s.xp)+' XP')
   bar(box,s.xp-d.floorXP,d.nextXP-d.floorXP,'Опыт до следующего уровня')
   const pins=line(box,'p12-pins')
   for(const k of d.pins){
     const idx=d.badges.findIndex(a=>a.key===k)
     if(idx<0)continue
     const item=line(pins,'p12-medal');icon(item,medals[idx]);el('b',item,d.badges[idx].name)
   }
   action(pins,d.pins.length?'Изменить витрину':'＋ В витрину',()=>jump('rewards'))
   const facts=el('div',box,'','p12-facts')
   for(const [label,value] of [['Скрап',s.scrap],['BP',s.bp],['Репутация',d.rep],['Рейды',s.raids],
       ['Сборы',s.events],['Контракты',s.contracts],['В голосе',(s.sec/3600).toLocaleString('ru',{maximumFractionDigits:1})+' ч']]){
     const cell=el('div',facts)
     el('div',cell,label);el('strong',cell,value)
   }
 }
 function overview(host,d){
   const stats=block(host,'Активность','Периоды включают сегодняшний день по Москве.')
   const dates=line(stats,'p12-chips')
   ;['7 дней','30 дней','Вайп'].forEach((label,i)=>btn(dates,label,()=>{period=i;draw()},period===i))
   const r=d.periods[period]
   const grid=el('div',stats,'','p12-facts')
   for(const [k,n] of [['Минут в голосе',Math.floor(r.voice/60)],['Сообщения',r.msg],['Сборы',r.event],['Рейды',r.raid],['Контракты',r.done]]){
     const cell=el('div',grid);el('div',cell,k);el('strong',cell,n)
   }
   el('p',stats,'С '+short(r.first)+(r.approximate?' · Первый день вайпа учтён целиком.':''))
   const split=el('div',host,'','p12-split')
   const job=block(split,'Личное задание','+ '+d.reward+' скрапа  ·  до 00:00 МСК')
   const m=d.mission
   if(m){
     el('h4',job,m.name)
     bar(job,m.count,m.goal,m.name)
     el('p',job,m.count+' / '+m.goal+' '+m.unit)
     if(m.paid)el('b',job,'✓ Награда получена','p12-good')
     else if(m.ready)action(job,'Забрать '+d.reward+' скрапа',()=>send('claim',m.key,'Награда зачислена'),'primary')
     else action(job,'Проверить прогресс',()=>send())
   }else{
     el('p',job,'Выберите одно задание на день. В зачёт пойдёт только активность после выбора.')
     const list=el('div',job,'','p12-stack')
     for(const a of d.choices)action(list,a.name+(a.available?'':' · лимита на сегодня не хватит'),()=>{
       if(confirm('Взять задание «'+a.name+'»? Следующий выбор будет доступен завтра.'))return send('start',a.key,'Задание принято')
     }).disabled=!a.available
   }
   const thanks=block(split,'Репутация · '+d.rep,'Одна благодарность в день даёт напарнику +1 к репутации. Повторить можно через 7 суток.')
   if(d.thanked)el('b',thanks,'✓ Сегодня вы уже сказали спасибо','p12-good')
   else if(!d.peers.length)el('p',thanks,'Здесь появятся доступные напарники после общего сбора или командного турнира. Учитываются последние 30 дней.')
   else{
     const select=el('select',thanks);select.setAttribute('aria-label','Выберите напарника')
     for(const p of d.peers)el('option',select,p.name+' · '+p.id.slice(-4)).value=p.id
     action(thanks,'Сказать спасибо',()=>{
       const p=d.peers.find(a=>a.id===select.value)
       if(p&&confirm('Поблагодарить '+p.name+'?'))return send('thanks',p.id,'Благодарность учтена')
     })
   }
 }
 function rewards(host,d){
   const open=d.badges.filter(a=>a.open).length
   const board=block(host,'Достижения · '+open+' из '+d.badges.length,'В витрине '+d.pins.length+' из 3 знаков. Открытые достижения также дают титулы.')
   const grid=el('div',board,'','p12-catalog')
   d.badges.forEach((a,i)=>{
     const pin=d.pins.includes(a.key)
     const card=el('div',grid,'','p12-tile'+(a.open?'':' p12-locked')+(pin?' p12-pinned':''))
     icon(card,medals[i]);el('b',card,a.name);el('p',card,a.hint)
     if(a.open)action(card,pin?'Снять с витрины':'В витрину',()=>send('pin',a.key,'Витрина обновлена')).disabled=!pin&&d.pins.length>=3
     else el('small',card,'Закрыто')
   })
   const pass=block(host,'Сезонный пропуск · '+d.tier+'/10','Сезон с '+short(d.season)+'. Каждые 100 BP приносят 25 скрапа. Начисления автоматические.')
   const steps=el('div',pass,'','p12-steps')
   for(let i=1;i<=10;i++){
     const paid=i<=d.paidTier
     const cell=el('div',steps,'',paid?'p12-paid':i<=d.tier?'p12-queued':'')
     el('b',cell,i*100+' BP');el('div',cell,paid?'✓ +25':i<=d.tier?'В очереди':'+25')
   }
   const week=block(host,'Награда недели','С понедельника '+short(d.week)+' · 50 XP и 50 скрапа за 3 часа в голосе.')
   bar(week,d.minutes,180,'Зачтённые минуты за неделю')
   el('b',week,d.minutes+' / 180 мин'+(d.weeklyPaid?' · Получено':d.minutes>=180?' · В очереди':''))
 }
 function rows(parent,items,render){
   if(!items.length){el('p',parent,'Записей пока нет.');return}
   const list=el('div',parent)
   let limit=0
   function next(){
     for(const item of items.slice(limit,limit+12))render(line(list,'p12-record'),item)
     limit+=12
     more.hidden=limit>=items.length
   }
   const more=action(parent,'Ещё записи',next)
   next()
 }
 function history(host,d){
   const box=el('div',host,'','p12-split')
   const raids=block(box,'Рейды · '+d.raids.length,'Только зачтённые выходы')
   rows(raids,d.raids,(node,r)=>{
     el('div',node,date(r.at)+' · '+r.name);el('b',node,signed(r.bp)+' BP')
   })
   const cups=block(box,'Турниры · '+d.cups.length,'Победы · '+d.wins)
   rows(cups,d.cups,(node,r)=>{
     const info=el('div',node);el('b',info,r.name);el('div',info,date(r.at)+' · '+r.mode);el('b',node,r.result)
   })
 }
 function wallet(host,d,s){
   const box=block(host,'Баланс · '+s.scrap+' скрапа','Последние 300 операций · время московское')
   const filters=line(box,'p12-chips')
   for(const [k,label] of [['all','Все'],['in','Начисления скрапа'],['out','Расходы скрапа']]){
     btn(filters,label,()=>{filter=k;draw()},filter===k)
   }
   rows(box,d.wallet.filter(r=>filter==='all'||(filter==='in'?r.scrap>0:r.scrap<0)),(row,r)=>{
     const left=el('div',row)
     el('b',left,r.reason);el('div',left,stamp(r.at)+' · Остаток '+r.balance)
     const num=el('div',row,'','p12-amount')
     if(r.scrap)el('b',num,signed(r.scrap)+' скр.',r.scrap>0?'p12-good':'p12-minus')
     el('div',num,[r.bp&&signed(r.bp)+' BP',r.xp&&signed(r.xp)+' XP'].filter(Boolean).join(' · '))
   })
   if(filter==='all'&&d.legacy.length){
     const log=el('details',box)
     el('summary',log,'Журнал до обновления · '+d.legacy.length)
     rows(log,d.legacy,(node,r)=>el('div',node,r))
   }
 }
 function look(host,d,s){
   const split=el('div',host,'','p12-split')
   const name=block(split,'Титул','Меняет подпись в карточке. Роли Discord сохраняются.')
   const select=el('select',name);select.setAttribute('aria-label','Титул профиля')
   for(const [k,label] of Object.entries(d.titles)){
     const opt=el('option',select,(k==='auto'?'По уровню · ':'')+label)
     opt.value=k;opt.selected=d.title===k
   }
   const save=action(name,'Сохранить титул',()=>send('title',select.value,'Титул сохранён'))
   save.disabled=true
   select.onchange=()=>{save.disabled=select.value===d.title}
   const frame=block(split,'Рамка','Открывается за достижения. Скрап не расходуется.')
   const controls=line(frame)
   for(const f of d.frames){
     const b=btn(controls,f.name+(f.open?'':' · '+f.need+' зн.'),()=>send('frame',f.key,'Рамка применена'),f.key===d.frame)
     b.disabled=!f.open||f.key===d.frame
   }
   if(!d.equip)return
   const store=block(host,'Фон профиля','Баланс · '+s.scrap+' скрапа. Купленные фоны можно менять бесплатно.')
   const tabs=line(store,'p12-chips')
   if(palette===undefined)palette=Math.floor(d.skin/9)
   for(let i=0;i<4;i++)btn(tabs,d.themes[i*9].palette,()=>{palette=i;preview=undefined;draw()},i===palette)
   const choice=d.themes[preview??(Math.floor(d.skin/9)===palette?d.skin:palette*9)]
   const pick=line(store,'p12-pick p12-tone'+palette+' p12-bg'+choice.id%9)
   icon(pick,icons[choice.id%9])
   const copy=el('div',pick)
   el('h4',copy,choice.name+' · '+choice.palette)
   if(choice.id===d.skin)el('b',copy,'✓ Используется')
   else{
     const cost=choice.owned?0:choice.price
     el('div',copy,cost>s.scrap?'Не хватает '+(cost-s.scrap)+' скрапа':cost?'Останется '+(s.scrap-cost)+' скрапа':'Есть в коллекции')
     action(pick,cost?'Купить за '+cost+' скрапа':'Применить',()=>{
       if(cost&&!confirm('Купить «'+choice.name+' · '+choice.palette+'» за '+cost+' скрапа и применить?'))return
       return send('skin',choice.id,'Фон применён')
     },'primary').disabled=cost>s.scrap
   }
   const list=el('div',store,'','p12-catalog')
   for(const a of d.themes.slice(palette*9,palette*9+9)){
     const item=btn(list,'',()=>{preview=a.id;draw()},a.id===choice.id)
     item.classList.add('p12-item','p12-tone'+palette,'p12-bg'+a.id%9)
     icon(item,icons[a.id%9]);el('b',item,a.name)
     el('div',item,a.id===d.skin?'Выбран':a.owned?'Куплен':a.price+' скр.')
   }
 }
 function draw(){
   root.replaceChildren()
   const d=data.player,s=data.stats
   const labels={overview:'Обзор',rewards:'Награды',history:'История',wallet:'Кошелёк',look:'Оформление'}
   if(!d.log){delete labels.wallet;if(tab==='wallet')tab='overview'}
   hero(d,s)
   const nav=line(root,'p12-nav');nav.setAttribute('aria-label','Разделы профиля')
   for(const [k,v] of Object.entries(labels))btn(nav,v,()=>jump(k),k===tab)
   action(nav,'Обновить',()=>send(null,null,'Профиль обновлён'),'p12-refresh')
   const body=el('div',root,'','p12-content')
   ;({overview,rewards,history,wallet,look})[tab](body,d,s)
 }
 draw()
}
