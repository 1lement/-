const titles57={copies:'Снимки настроек',map:'Карта Rust',people:'Сводка состава',analytics:'Аналитика',interviews:'Собеседования',leave:'Отпуска',public:'Страница клана',history:'Действия штаба',rights:'Права',rules:'Автоматизации'}
const date57=t=>t?new Date(t*1000).toLocaleString('ru'):'—'
function field57(root,name,value='',type='text'){
 const label=el('label',root,name),input=el(type==='area'?'textarea':'input',label)
 if(type!=='area')input.type=type
 if(type==='checkbox')input.checked=!!value
 else input.value=value
 return input
}
function select57(root,name,items){
 const s=el('select',el('label',root,name))
 for(const [key,title] of items)s.add(new Option(title,key))
 return s
}
function do57(root,name,fn,cls=''){
 const b=action(root,name,()=>Desk.run(b,fn),cls)
 return b
}
function list57(root,items,render){
 const input=field57(root,'Поиск','', 'search'),list=el('div',root)
 function draw(){
 list.replaceChildren()
 const q=input.value.toLowerCase(),rows=items.filter(x=>JSON.stringify(x).toLowerCase().includes(q))
 el('small',list,'Найдено · '+rows.length)
 let limit=0
 function more(){
 rows.slice(limit,limit+35).forEach(x=>render(el('div',list,'','entry57'),x))
 limit+=35
 if(limit<rows.length){const b=action(list,'Показать ещё',()=>{b.remove();more()})}
 }
 more()
 }
 input.oninput=draw;draw()
}
async function studio57(root,section,gid,d=null){
 root.classList.add('studio57')
 if(section==='calc')return calc57(root)
 if(section==='look')return look57(root)
 if(!d)d=await api('studio',{section,gid})
 if(!root.isConnected)return
 root.replaceChildren()
 async function save(value,op='save',view){
 const next=await api('studio',{section,gid,op,value,rev:d.rev})
 view?.close(true)
 root.dispatchEvent(new CustomEvent('revision',{detail:next.rev}))
 toast(next.warning||'Сохранено')
 await studio57(root,section,gid,next)
 }
 if(section==='map')return map57(root,d,save)
 if(section==='copies'){
 el('p',root,'Хранятся четыре последних снимка на этом сервере. Можно вернуть один раздел. Перед восстановлением текущие параметры сохранятся автоматически. Права и секреты в снимки не входят.')
 do57(root,'Создать снимок',()=>save({}),'primary')
 do57(root,'Экспорт настроек JSON',()=>download57('BUNKER-'+gid+'.json',JSON.stringify(d.portable,null,2)))
 el('p',root,'В JSON входят только параметры опыта, голоса, защиты, отряда и режим журнала. Импорт доступен для того же сервера.')
 const file=field57(root,'Импорт настроек','','file');file.accept='.json'
 const preview=el('div',root)
 file.onchange=async()=>{
   preview.replaceChildren()
   try{
     const f=file.files[0]
     if(!f||f.size>65536)throw Error()
     const portable=JSON.parse(await f.text())
     if(portable.format!==11||portable.guild!==String(gid)||!portable.settings)throw Error()
     const groups=Object.keys(portable.settings)
     if(!groups.length||groups.some(k=>!Object.hasOwn(d.portable.settings,k)))throw Error()
     for(const k of groups)el('p',preview,k+' · '+JSON.stringify(d.portable.settings[k])+' → '+JSON.stringify(portable.settings[k]))
     do57(preview,'Применить импорт',async()=>{
       if(!confirm('Сохранить текущие настройки и применить файл?'))return
       await save({portable,version:d.version})
       location.reload()
     })
   }catch{el('p',preview,'Проверьте файл, версию и сервер.','warn')}
 }
 el('h4',root,'Локальные копии баз')
 const controls=el('div',root,'','service11')
 const hours=select57(controls,'Интервал',[6,12,24,48].map(n=>[n,n+' ч']))
 hours.value=d.hours
 const keep=field57(controls,'Хранить автокопий',d.keep,'number');keep.min=2;keep.max=30
 do57(root,'Сохранить расписание',()=>{
   if(keep.valueAsNumber<d.keep&&!confirm('Лишние автокопии удалятся после следующего успешного снимка. Продолжить?'))return
   return save({hours:Number(hours.value),keep:keep.valueAsNumber})
 })
 do57(root,'Создать копию баз',async()=>{
   await api('studio',{section:'copies',op:'database',gid,rev:d.rev})
   toast('Копия сохранена и проверена')
   await studio57(root,section,gid)
 })
 el('p',root,'Полные базы содержат закрытые данные и хранятся на хосте. Восстановление выполняется с остановленным ботом по BACKUP-RESTORE.md.')
 for(const f of d.databases)el('p',root,date57(f.ts)+' · '+(f.auto?'auto8/':'exports8/')+f.name+' · '+(f.size/1048576).toFixed(2)+' МБ')
 el('h4',root,'Вернуть отдельный раздел')
 const labels={clan:'Клан',voice:'Голос',logmode:'Журнал',moderation:'Модерация',support:'Поддержка',xp:'Опыт',rates:'Награды',guard:'Пороги фильтра',rooms:'Приваты',greetings:'Доставка приветствий',questions:'Вопросы',plus:'Набор, оформление и Rust'}
 for(const copy of d.copies){
 const row=el('div',root,'','entry57')
 el('b',row,date57(copy.ts))
 if(!copy.changed.length)el('p',row,'Совпадает с текущими настройками')
 labels.squad='Отряд'
 for(const group of copy.changed)do57(row,'Вернуть · '+labels[group],async()=>{
 if(!confirm('Восстановить раздел «'+labels[group]+'»?'))return
 await save({group,restore:copy.id,version:d.version})
 location.reload()
 })
 }
 }
 if(section==='rights'){
 el('p',root,'Права участника и его ролей складываются. Доступ проверяется при каждом запросе. Сейф, управление ролями и автоматизации остаются у владельца.')
 const sel=select57(root,'Участник или роль',d.choices)
 const boxes=['map','analytics','people','leave','interviews'].map(k=>[k,field57(root,titles57[k]+(['map','leave','interviews'].includes(k)?' · изменение':' · просмотр'),false,'checkbox')])
 sel.onchange=()=>boxes.forEach(([k,c])=>c.checked=(d.acl[sel.value]||[]).includes(k));sel.onchange()
 const applyAccess=do57(root,'Сохранить доступ',()=>save({key:sel.value,scopes:boxes.filter(x=>x[1].checked).map(x=>x[0])}),'primary')
 Desk.draft(root,()=>applyAccess.click(),()=>studio57(root,section,gid,d))
 for(const [key,perms] of Object.entries(d.acl)){
 const row=el('div',root,'','entry57')
 el('b',row,new Map(d.choices).get(key)||key);el('p',row,perms.map(k=>titles57[k]).join(' · '))
 do57(row,'Отозвать',()=>save({key,scopes:[]}))
 }
 }
 if(section==='public'){
 const visible=field57(root,'Опубликовать для всех',d.page.enabled,'checkbox')
 const recruit=field57(root,'Открыт набор',d.page.recruit,'checkbox')
 const body=field57(root,'Описание без закрытых данных',d.page.description||'','area');body.maxLength=900
 const applyPublic=do57(root,'Сохранить',()=>save({enabled:visible.checked,recruit:recruit.checked,description:body.value||'Клан Rust'}),'primary')
 Desk.draft(root,()=>applyPublic.click(),()=>studio57(root,section,gid,d))
 if(d.page.enabled)el('a',root,'Открыть страницу ↗','button').href='/clan?g='+gid
 }
 if(section==='rules'){
   const kinds={daily:'Каждый день · час по МСК',meeting:'До сбора · минут',voice:'В голосовых от',tickets:'Обращений от',applications:'Заявок от',wipe:'До вайпа · минут',trial_end:'До конца испытания · минут',leave_end:'До конца отпуска · минут'}
   const days=['Пн','Вт','Ср','Чт','Пт','Сб','Вс']
   function edit(r={}){
     const view=Desk.drawer(r.id?'Настроить правило':'Новое правило'),box=view.box
     const kind=select57(box,'Событие',Object.entries(kinds))
     kind.value=r.kind||'daily'
     const limit=field57(box,'Порог или час по МСК',r.limit??18,'number')
     kind.onchange=()=>{
       limit.min=kind.value==='daily'?0:1
       limit.max=kind.value==='daily'?23:['meeting','wipe','trial_end','leave_end'].includes(kind.value)?10080:1000
     }
     kind.onchange()
     const group=el('div',box,'','week')
     const checks=days.map((t,i)=>field57(group,t,!r.days||r.days.includes(i),'checkbox'))
     const members=field57(box,'Минимум участников',r.members||0,'number')
     const cooldown=field57(box,'Пауза, мин',r.cooldown||5,'number')
     Object.assign(members,{min:0,max:10000000});Object.assign(cooldown,{min:5,max:1440})
     const target=select57(box,'Действие',[['channel','Отправить в Discord-канал'],['journal','Записать в журнал']])
     target.value=r.action||(d.channels.length?'channel':'journal')
     const channel=select57(box,'Канал',[['','Выберите канал'],...d.channels])
     channel.value=r.channel||''
     target.onchange=()=>{channel.parentElement.hidden=channel.disabled=target.value!=='channel';channel.required=!channel.disabled}
     target.onchange()
     if(!d.channels.length)el('a',box,'Настроить каналы','button').href='/panel?section=channels'
     const text=field57(box,'Текст уведомления',r.body||'','area')
     for(const f of [limit,members,cooldown,text])f.required=true
     text.maxLength=1200
     el('p',box,'Доступны {server}, {member_count} и {date} по МСК.')
     do57(box,'Сохранить правило',()=>{
       if(!Desk.valid(box))return
       const selected=checks.flatMap((c,i)=>c.checked?[i]:[])
       if(!selected.length){Desk.invalid(checks[0],'Выберите дни недели.');return}
       return save({id:r.id,kind:kind.value,limit:+limit.value,action:target.value,channel:channel.value,body:text.value,members:+members.value,cooldown:+cooldown.value,days:selected},'save',view)
     },'primary')
   }
   if(d.rules.length<12)action(root,'Создать правило',()=>edit(),'primary')
   else el('p',root,'Использованы все 12 правил. Измените одно из них.')
   for(const r of d.rules){
     const row=el('div',root,'','entry57')
     el('b',row,kinds[r.kind]+' '+r.limit+' → '+(r.action==='journal'?'Журнал':'#'+(new Map(d.channels).get(r.channel)||'канал удалён')))
     el('p',row,r.body);el('small',row,'Последняя попытка · '+date57(r.last))
     action(row,'Настроить правило',()=>edit(r))
     do57(row,'Удалить',()=>confirm('Удалить правило?')&&save({id:r.id},'delete'))
   }
 }
 if(section==='leave'||section==='interviews'){
 if(d.active){el('h4',root,'В отпуске · '+d.active.length);for(const [n,t] of d.active)el('p',root,n+' до '+date57(t))}
 el('h4',root,'На рассмотрении')
 list57(root,d.cases,(row,z)=>{
 el('b',row,z.name+' · '+z.status)
 if(z.summary)el('p',row,z.summary)
 if(z.channel)el('a',row,'Открыть в Discord ↗','button').href='https://discord.com/channels/'+gid+'/'+z.channel
 if(section==='leave'){
 el('p',row,'Срок · '+z.days+' дн.')
 for(const [op,t] of [['approve','Одобрить'],['deny','Отклонить']])do57(row,t,()=>confirm(t+' отпуск для '+z.name+'?')&&save({key:z.key},op))
 }else{
 if(z.when)el('p',row,'Назначено · '+date57(z.when))
 const when=field57(row,'Местное время','','datetime-local')
 do57(row,'Назначить',()=>save({key:z.key,when:Math.floor(Date.parse(when.value)/1000)}))
 }
 })
 }
 if(section==='people'){
 d.people.sort((a,b)=>b[1]-a[1])
 list57(root,d.people,(r,[n,bp,xp,events,miss,sec,leave])=>{
 el('b',r,n+' · '+bp+' BP · '+xp+' XP')
 el('p',r,'Сборы '+events+' / пропуски '+miss+' · голос '+Math.round(sec/3600)+' ч'+(leave*1000>Date.now()?' · отпуск до '+date57(leave):''))
 })
 }
 if(section==='history')return journal11(root,gid,d)
 if(section==='analytics'){
 if(location.pathname!=='/demo')do57(root,'Экспорт CSV · Pro',async()=>{const data=await api('analytics-export',{gid});const rows=['Дата;Сообщения;Секунды в голосе',...data.days.map(r=>r.join(';'))];const url=URL.createObjectURL(new Blob(['\ufeff'+rows.join('\r\n')],{type:'text/csv;charset=utf-8'}));const link=document.createElement('a');link.href=url;link.download='bunker-analytics.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});
 const period=select57(root,'Период',[[7,'Неделя'],[14,'Две недели'],[30,'30 дней']])
 const box=el('div',root)
 function draw(){
 box.replaceChildren()
 const n=+period.value,rows=d.days.slice(-n)
 for(const [i,title,f] of [[1,'Сообщения',1],[2,'Часы в голосовых',3600]]){
 const sum=a=>a.reduce((s,x)=>s+x[i],0)/f,cur=sum(rows),prev=sum(d.days.slice(-2*n,-n))
 const peak=rows.reduce((a,b)=>a[i]>=b[i]?a:b)
 const row=el('section',box,'','entry57')
 el('small',row,title);el('h3',row,cur.toLocaleString('ru',{maximumFractionDigits:1}))
 el('p',row,'Активных дней · '+rows.filter(x=>x[i]>0).length+' / '+n+(cur?' · пик '+peak[0]:''))
 if(n<=14)el('p',row,'К прошлому периоду · '+(prev?((cur-prev)*100/prev).toFixed(1)+'%':'нет базы сравнения'))
 const bars=el('div',row,'','bars57')
 for(const v of rows){const bar=el('i',bars);bar.style.height=Math.max(2,100*v[i]/Math.max(1,peak[i]))+'%';bar.title=v[0]+' · '+(v[i]/f).toFixed(i===1?0:1)}
 }
 el('p',box,'Сейчас в голосовых · '+d.voice+' / Заявок · '+d.applications+' / На испытании · '+(d.trial??'—'))
 }
 period.onchange=draw;draw()
 }
}
function calc57(root){
 const presets={
 'Рейд · прогноз разрушений':[],
 'Электричество':[['Заряд, rWm',24000],['Расход, rW',40],['Генерация, rW',0]],
 'Содержание базы':[['Запас ресурса',12000],['Расход за сутки',3600]],
 'Переплавка':[['Руда',3000],['Единиц в минуту на печь',30],['Печи',3]],
 'Крафт':[['Изделия',10],['Выход за цикл',1],['Секунд на цикл',15],['Ресурс на цикл',20]]
 }
 const mode=select57(root,'Инструмент',Object.keys(presets).map(k=>[k,k])),box=el('div',root)
 function draw(){
 box.replaceChildren()
 if(mode.selectedIndex===0){raidForecast(box);return}
 const fields=presets[mode.value].map(([n,v])=>field57(box,n,v,'number')),out=el('div',box,'','entry57')
 function update(){
 const vals=fields.map(f=>+f.value),[a,b,c,d]=vals,n=a*4+b*8+c*15
 const result=[n+' ракет · '+n*1400+' серы · не хватает '+Math.max(0,n*1400-d)+' серы',b>c*.8?Math.floor(a/(b-c*.8))+' мин до разряда':'Баланс положительный или нулевой',b?(24*a/b).toFixed(1)+' ч':'Нет расхода',b*c?Math.ceil(a/b/c)+' мин':'Укажите скорость и число печей',b?Math.ceil(a/b)*d+' ресурса · '+Math.ceil(a/b)*c+' сек':'Укажите выход за цикл']
 out.textContent=fields.some(f=>!f.value||!Number.isFinite(+f.value)||+f.value<0||+f.value>1e8)||(mode.selectedIndex===0&&vals.some(x=>!Number.isInteger(x)))?'Проверьте числа':result[mode.selectedIndex]
 }
 for(const f of fields)f.oninput=update;update()
 el('p',box,'КПД зарядки · 80%. Уточняйте коэффициенты модифицированных серверов.')
 }
 mode.onchange=draw;draw()
}
function map57(root,d,save){
 const changed=()=>root.dispatchEvent(new Event('draft'))
 const current=d.current,pts=[...(current.points||[])]
 const kinds={base:'База',danger:'Опасность',meet:'Сбор',route:'Маршрут',monument:'Монумент'}
 const colors=['#ffa057','#ff515b','#64ecc0','#70ceff','#d693ff']
 el('p',root,'Выберите тип, укажите подпись и нажмите на карту. Общие метки сохраняются на сервере. Подложка из файла остаётся в этом браузере до закрытия раздела.')
 const grid=el('div',root,'','fields57')
 const seed=field57(grid,'Seed или название',current.seed||'Текущий вайп'),size=field57(grid,'Сторона, м',current.size||4500,'number')
 const kind=select57(grid,'Слой',Object.entries(kinds)),name=field57(grid,'Подпись')
 const file=field57(grid,'Изображение карты','','file');file.accept='image/png,image/jpeg,image/webp'
 const zoom=field57(grid,'Масштаб',1,'range');zoom.min=1;zoom.max=4;zoom.step=.5
 const filters=el('div',root,'','filter57'),layers=Object.keys(kinds).map(k=>field57(filters,kinds[k],true,'checkbox'))
 const pane=el('div',root,'','map57'),canvas=el('canvas',pane);canvas.width=canvas.height=1200
 const ctx=canvas.getContext('2d'),info=el('p',root),list=el('div',root)
 let photo
 file.onchange=async()=>{
 const f=file.files[0];if(!f)return
 if(f.size>8000000||!['image/png','image/jpeg','image/webp'].includes(f.type))return toast('PNG, JPEG или WebP до 8 МБ')
 try{photo=await createImageBitmap(f,{resizeWidth:1200,resizeHeight:1200});draw()}catch{toast('Не удалось прочитать карту')}
 }
 function draw(){
 const meters=Math.min(8000,Math.max(1000,+size.value||4500)),n=Math.round(meters/150)
 const coord=(x,y)=>{const a=Math.min(n-1,Math.floor(x*n/10000));return (a>=26?String.fromCharCode(64+Math.floor(a/26)):'')+String.fromCharCode(65+a%26)+(Math.min(n-1,Math.floor(y*n/10000)))}
 canvas.style.width=zoom.value*100+'%'
 ctx.fillStyle='#13262a';ctx.fillRect(0,0,1200,1200)
 if(photo)ctx.drawImage(photo,0,0,1200,1200)
 ctx.font='15px Inter';ctx.strokeStyle='#d5fff83d';ctx.fillStyle='#e3f6ffaa';ctx.lineWidth=1
 for(let x=0;x<n;x++)for(let y=0;y<n;y++){
 const step=1200/n
 ctx.strokeRect(x*step,y*step,step,step)
 if(n<=35||x===0||y===0)ctx.fillText(coord((x+.1)*10000/n,(y+.1)*10000/n),x*step+2,y*step+16)
 }
 let last=null,total=0
 list.replaceChildren()
 pts.forEach((p,i)=>{
 const j=Object.keys(kinds).indexOf(p.kind)
 if(!layers[j].checked)return
 const x=p.x*.12,y=p.y*.12
 if(p.kind==='route'){
 if(last){ctx.strokeStyle=colors[j];ctx.lineWidth=4;ctx.beginPath();ctx.moveTo(...last);ctx.lineTo(x,y);ctx.stroke();total+=Math.hypot(x-last[0],y-last[1])*meters/1200}
 last=[x,y]
 }
 ctx.beginPath();ctx.arc(x,y,10,0,7);ctx.fillStyle=colors[j];ctx.fill()
 ctx.font='bold 22px Inter';ctx.strokeStyle='#0a1014';ctx.lineWidth=5
 const t=p.name.slice(0,30),left=Math.max(2,Math.min(x+15,1195-ctx.measureText(t).width))
 ctx.strokeText(t,left,Math.max(23,y));ctx.fillText(t,left,Math.max(23,y))
 const row=el('div',list,'','mark57')
 el('b',row,coord(p.x,p.y)+' · '+kinds[p.kind]+' · '+p.name)
 action(row,'Убрать',()=>{pts.splice(i,1);changed();draw()})
 })
 info.textContent='Маршрут по прямым отрезкам · '+Math.round(total)+' м / Меток · '+pts.length
 }
 canvas.onclick=e=>{
 if(pts.length>=100)return toast('Достигнут предел меток')
 const rect=canvas.getBoundingClientRect()
 pts.push({x:Math.round((e.clientX-rect.left)*10000/rect.width),y:Math.round((e.clientY-rect.top)*10000/rect.height),kind:kind.value,name:name.value.trim()||kinds[kind.value]+' '+(pts.length+1)})
 layers[kind.selectedIndex].checked=true;name.value='';changed();draw()
 }
 seed.onchange=size.onchange=changed
 for(const f of [zoom,size,...layers])f.oninput=draw
 const bar=el('div',root);list.before(bar)
 do57(bar,'Сохранить карту',()=>save({size:+size.value,seed:seed.value,points:pts}),'primary')
 action(bar,'Отменить метку',()=>{pts.pop();changed();draw()})
 if(current.seed)do57(bar,'Новый вайп',()=>confirm('Архивировать сохранённую карту? Несохранённые метки исчезнут.')&&save({},'archive'))
 for(const old of d.archives)if(old.seed)action(root,'Загрузить из архива · '+old.seed,()=>{if(confirm('Заменить черновик архивной картой?')){pts.splice(0,pts.length,...old.points);size.value=old.size;seed.value=old.seed;photo=null;changed();draw()}})
 draw()
}
function journal11(root,gid,initial){
 const filters=el('div',root,'','service11')
 const options=values=>[['','Все'],...values.map(x=>[x,x])]
 const category=select57(filters,'Категория',options(initial.categories))
 const level=select57(filters,'Важность',options(['Ошибка','Отказ','Действие']))
 const actor=field57(filters,'Discord ID'),query=field57(filters,'Действие или код ошибки')
 const period=select57(filters,'Период',[['1','24 часа'],['7','7 дней'],['30','30 дней'],['custom','Свой период']])
 const start=field57(filters,'Начало','','datetime-local'),end=field57(filters,'Конец','','datetime-local')
 period.onchange=()=>{start.parentElement.hidden=end.parentElement.hidden=period.value!=='custom'}
 period.onchange()
 const bar=el('div',root,'','actions'),list=el('section',root)
 let params={start:initial.start,end:initial.end},seq=0
 function read(){
   const now=Math.floor(Date.now()/1000)
   const custom=period.value==='custom'
   const from=custom?Date.parse(start.value)/1000:now-86400*Number(period.value)
   const to=custom?Date.parse(end.value)/1000:now+1
   if(!(from<to))throw Error('Проверьте начало и конец периода.')
   return {start:from,end:to,actor:actor.value.trim(),query:query.value.trim(),level:level.value,category:category.value}
 }
 const fetchRows=extra=>api('studio',{section:'history',gid,...extra})
 function line(r){return [date57(r.last),r.category,r.level,r.action,r.actor,r.code,r.cause,r.count>1?'Повторов · '+r.count+' с '+date57(r.first):'',r.hint].filter(Boolean).join(' · ')}
 async function load(next,offset=0){
   const id=++seq,sk=Desk.skeleton(list);list.prepend(sk)
   const data=await fetchRows({...next,offset}).finally(()=>sk.remove())
   if(id!==seq)return
   params=next;render(data)
 }
 function render(d){
   list.replaceChildren()
   if(!d.items.length)Desk.empty(list,'Нет записей за этот период.','Уберите фильтры или расширьте период поиска.','Показать 30 дней',()=>{
     category.value=level.value=actor.value=query.value='';period.value='30';period.onchange();load(read()).catch(e=>Desk.failure(e))
   },'ScrollText')
   for(const r of d.items){
     const row=el('article',list,'','entry57')
     el('small',row,[date57(r.last),r.category,r.actor].join(' · '))
     el('h4',row,r.level+' · '+r.action)
     if(r.count>1)el('p',row,'Событий · '+r.count+' · впервые '+date57(r.first))
     if(r.hint||r.code||r.cause){
       const details=el('details',row,'','compact-changes')
       el('summary',details,'Подробности события')
       el('p',details,[r.code,r.cause,r.hint].filter(Boolean).join(' · '),'warn')
     }
   }
   if(d.offset)do57(list,'Назад',()=>load(params,d.offset-30))
   if(d.more)do57(list,'Далее',()=>load(params,d.offset+30))
 }
 do57(bar,'Применить фильтры',()=>load(read()),'primary')
 for(const ext of ['txt','json'])do57(bar,'Скачать '+ext.toUpperCase(),async()=>{
   const d=await fetchRows({...read(),export:true})
   if(d.more)throw Error('Больше 1000 записей. Сократите период для экспорта.')
   download57('BUNKER-journal.'+ext,ext==='txt'?d.items.map(line).join('\n'):JSON.stringify(d.items,null,2))
 })
 el('p',root,'Одинаковые ошибки объединяются за выбранный период. Для поиска отдельного случая введите код #ERR. Экспорт содержит до 1000 записей без текста сообщений.')
 render(initial)
}

async function ops57(root){
 const d=await api('ops',{})
 root.replaceChildren()
 el('p',root,'Копии игровых баз и журналов · '+d.copies.length+' / 3. Восстановление вручную на остановленном боте.')
 for(const [t,n] of d.copies)el('div',root,date57(t)+' · '+(n/1048576).toFixed(2)+' МБ')
 do57(root,'Создать копию',async()=>{if(!confirm('Сделать копию всех игровых баз? Останутся три последних архива.'))return;await api('ops',{op:'backup'});await ops57(root)})
 list57(root,d.servers,(r,[n,loaded,access,rules])=>{el('b',r,n);el('p',r,(loaded?'Загружен':'Не загружен')+' · '+(access?'Доступен':'Ограничен')+' · правил '+rules)})
}
async function ideas57(values={}){
 const d=await api('ideas',values)
 page('СООБЩЕСТВО','Предложения')
 el('p',main,'Идеи проходят модерацию. Не указывайте пароли, коды и личные данные.')
 if(d.logged){
 const text=field57(main,'Предложение','','area');text.maxLength=600
 do57(main,'Отправить на проверку',()=>ideas57({op:'suggest',text:text.value}),'primary')
 }else el('a',main,'Войти через Discord','button').href='/oauth/start'
 const labels={open:'Опубликовано',pending:'На проверке',plan:'В планах',done:'Готово',hidden:'Скрыть'}
 list57(main,d.items,(row,i)=>{
 el('small',row,labels[i.state]+' · Голосов '+i.score);el('p',row,i.body)
 if(d.logged&&['open','plan'].includes(i.state))do57(row,i.voted?'Снять голос':'Поддержать',()=>ideas57({op:'vote',key:i.id}))
 if(d.developer)for(const state of ['open','plan','done','hidden'])if(state!==i.state)do57(row,labels[state],()=>ideas57({op:'review',key:i.id,state}))
 })
}
async function other57(){
 const gid=new URLSearchParams(location.search).get('g')
 if(route==='/ideas')return ideas57()
 if(route==='/clan'){
 const d=await api('clan',{key:gid})
 page('КЛАН RUST',d.name)
 const card=el('div',main,'','sunset')
 el('small',card,d.recruit?'ОТКРЫТ НАБОР':'НАБОР ЗАКРЫТ')
 el('h2',card,d.name);el('div',card,'Участников Discord · '+(d.count??'—'))
 el('p',main,d.description,'entry57');return
 }
 const d=await api('studio',{gid,section:'menu'})
 page('ШТАБ',d.guild)
 const nav=el('div',main,'','tools'),zone=el('article',main)
 function open(k){
 zone.replaceChildren();el('h3',zone,titles57[k]);studio57(el('div',zone),k,gid).catch(trouble)
 }
 for(const k of d.rights)action(nav,titles57[k],()=>open(k))
 open(d.rights[0])
}
function style57(){
 try{document.body.dataset.accent=localStorage.accent57||'';document.body.classList.toggle('compact57',localStorage.compact57==='true');document.body.classList.toggle('still57',localStorage.still57==='true')}catch{}
}
function look57(root){
 el('p',root,'Настройки оформления сохраняются в этом браузере.')
 const select=select57(root,'Акцент',[['','Ржавчина'],['mint','Мята'],['ice','Лёд'],['lilac','Сирень']])
 select.value=document.body.dataset.accent
 select.onchange=()=>{localStorage.accent57=select.value;style57()}
 for(const [k,n] of [['compact57','Компактное меню'],['still57','Отключить анимации']]){
 const box=field57(root,n,document.body.classList.contains(k),'checkbox')
 box.onchange=()=>{localStorage[k]=box.checked;style57()}
 }
}
style57()
if(['/ideas','/team','/clan'].includes(route))other57().catch(e=>{if(e.message==='404')page('КЛАН','Страница не опубликована');else trouble(e)})
function download57(name,text){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}))
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
