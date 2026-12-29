// RustClash, hard side, Assault Rifle, stuck Beancan. Damage in 1/10000 HP.
const raid07=(()=>{
 const names=['C4','Ракета','Сатчель','Разрывные 5.56','40mm HE','Бобовка']
 const wood=[495,247.65,91.5,5.259,31.61,19.5]
 const stone=[275,137.65,51.5,2.755,17.61,11]
 const metal=[275,137.575,43.5,2.5075,17.555,9]
 const door=[440,220.375,70,4.008,28.275,14.5]
 const targets=[
 ['Стены','Каменная стена',500,stone,'stone-wall'],
 ['Стены','Деревянная стена',250,wood,'wooden-wall'],
 ['Стены','Металлическая стена',1000,metal,'metal-wall'],
 ['Стены','Стена МВК',2000,metal,'armored-wall'],
 ['Двери и люки','Деревянная дверь',200,[1100,550.375,170,11.27,70.275,35],'wooden-door'],
 ['Двери и люки','Металлическая дверь',250,door,'sheet-metal-door'],
 ['Двери и люки','Гаражная дверь',600,door,'garage-door'],
 ['Двери и люки','Дверь МВК',1000,door,'armored-door'],
 ['Двери и люки','Люк с лестницей',250,door,'ladder-hatch'],
 ['Окна','Деревянная решётка',250,wood,'wooden-window-bars'],
 ['Окна','Металлическая решётка',500,metal,'metal-window-bars'],
 ['Окна','Укреплённое стекло',500,metal,'reinforced-glass-window'],
 ['Объекты','Шкаф',100,[2200,550.375,322,11.27,70.275,30.5],'tool-cupboard'],
 ['Объекты','Внешняя каменная стена',500,stone,'high-external-stone-wall']
 ]
 const clamp=(v,max=9999)=>Math.min(max,Math.max(0,Math.floor(Number(v)||0)))
 function craft([c,r,s,a,h,b]){
  const pairs=Math.ceil(a/2), charges=c*20+r*10, cans=s*4+b
  const powder=charges*50+r*150+cans*60+pairs*20
  return {'Сера':powder*2+charges*10+pairs*10,'Порох':powder,'Уголь':powder*3,
   'Фрагменты металла':charges*10+cans*20+pairs*10,'Топливо НК':charges*3,
   'Ткань':5*c+10*s,'Техмусор':2*c,'Трубы':2*r,'Верёвка':s,'40mm HE из лута':h}
 }
 function plan(index,q){
  const [, ,hp,values]=targets[index], full=hp*10000
  const hits=values.map(x=>Math.round(x*10000))
  let left=full,count=0,total=0
  // Apply whole shots in inventory order. Overkill never transfers.
  hits.forEach((hit,i)=>{
   let shots=q[i]
   total+=hit*shots
   const first=Math.ceil(left/hit)
   if(shots<first){left-=shots*hit;return}
   shots-=first
   const per=Math.ceil(full/hit)
   count+=1+Math.floor(shots/per)
   left=full-(shots%per)*hit
  })
  return {count,total:total/10000,left:left/10000,first:Math.max(0,full-total)/10000,
   need:hits.map(d=>Math.ceil(left/d)),single:hits.map(d=>Math.ceil(full/d))}
 }
 return {names,targets,clamp,craft,plan}
})()
if(typeof module!=='undefined')module.exports=raid07

// Informational thumbnails from the user-selected Rust wiki. A local
// pictogram remains visible when third-party images cannot be loaded.
const raidWiki='https://ru-wiki.rustclash.com/'
const raidItems=['explosive.timed','ammo.rocket.basic','explosive.satchel','ammo.rifle.explosive','ammo.grenadelauncher.he','grenade.beancan']
const raidTargets=['bb/level_stone40.png','bb/level_wood40.png','bb/level_metal40.png','bb/level_top40.png','items40/door.hinged.wood.png','items40/door.hinged.metal.png','items40/wall.frame.garagedoor.png','items40/door.hinged.toptier.png','items40/floor.ladder.hatch.png','items40/wall.window.bars.wood.png','items40/wall.window.bars.metal.png','items40/wall.window.bars.toptier.png','items40/cupboard.tool.png','items40/wall.external.high.stone.png']
function raidImage(root,path,fallback){
 const slot=el('span',root,'','raid-thumb')
 const mark=el('span',slot,fallback,'raid-fallback');mark.setAttribute('aria-hidden','true')
 const img=el('img',slot,'');img.alt='';img.referrerPolicy='no-referrer'
 img.onload=()=>{mark.hidden=true;img.hidden=false}
 img.onerror=()=>{img.hidden=true;mark.hidden=false}
 img.hidden=true;img.src=raidWiki+'img/'+path
}
function raidForecast(root){
 const {names,targets,clamp,craft,plan}=raid07
 const fmt=n=>n.toLocaleString('ru',{maximumFractionDigits:2})
 const single=(i,n)=>names.map((_,j)=>i===j?n:0)
 const cost=(i,n)=>i===4?'Из лута':fmt(craft(single(i,n)).Сера)+' серы'
 const wrap=el('div',root,'','raid-forecast')
 const top=el('div',wrap,'','raid-metrics')
 const makeMetric=(label,icon)=>{const box=el('div',top,'','raid-metric');if(icon)raidImage(box,icon,'◆');const body=el('div',box);el('small',body,label);return el('strong',body,'0')}
 const sulfur=makeMetric('Сера для крафта','items40/sulfur.png'),total=makeMetric('Предметов в инвентаре'),possible=makeMetric('Типов целей доступно')
 const columns=el('div',wrap,'','raid-layout')
 const inv=el('section',columns,'','raid-panel'),forecast=el('section',columns,'','raid-panel')
 const btn=(parent,text,fn,cls='button')=>{const b=el('button',parent,text,cls);b.type='button';b.onclick=fn;return b}
 const invHead=el('div',inv,'','raid-heading');el('h3',invHead,'Инвентарь рейдера')
 btn(invHead,'Очистить',()=>{inputs.forEach(v=>v.value=0);draw()})
 const inventory=el('div',inv,'','raid-inventory')
 const inputs=names.map((name,i)=>{
  const item=el('div',inventory,'','raid-stock'),head=el('div',item,'','raid-stock-head')
  raidImage(head,'items40/'+raidItems[i]+'.png',['C4','R','S','5.56','HE','B'][i])
  const text=el('div',head);el('b',text,name);el('small',text,i===3?'25 серы / шт.':cost(i,1))
  const step=el('div',item,'','raid-step')
  const change=d=>{input.value=clamp(Number(input.value)+d);draw()}
  btn(step,'−',()=>change(-1),'raid-minus').setAttribute('aria-label','Убавить '+name)
  const input=el('input',step,'')
  input.type='text';input.inputMode='numeric';input.value=0;input.setAttribute('aria-label',name)
  input.oninput=()=>{if(input.value!=='')input.value=clamp(input.value);draw()}
  input.onblur=()=>input.value=clamp(input.value)
  btn(step,'+',()=>change(1),'raid-plus').setAttribute('aria-label','Добавить '+name)
  return input
 })
 const resources=el('details',inv,'','raid-expand')
 el('summary',resources,'Ресурсы для крафта')
 const resourceGrid=el('div',resources,'','raid-resource-grid')
 const fh=el('div',forecast,'','raid-heading');el('h3',fh,'Прогноз разрушений')
 const sl=el('label',fh,'Сплеш ракет','raid-splash');const splash=el('input',sl)
 splash.type='checkbox';splash.onchange=draw
 const splashSettings=el('div',forecast,'','raid-splash-settings')
 const percent=el('input',el('label',splashSettings,'Доля урона по соседней цели, %'))
 Object.assign(percent,{type:'number',min:0,max:100,value:50})
 percent.oninput=()=>{if(percent.value!=='')percent.value=clamp(percent.value,100);draw()}
 el('small',splashSettings,'Приблизительно: зависит от расстояния и укрытий.')
 el('p',forecast,'Каждая карточка — отдельный сценарий с полным инвентарём.','raid-hint')
 const empty=el('p',forecast,'Добавьте взрывчатку, чтобы рассчитать прогноз.','raid-empty')
 const cards=[]
 const groups=new Map()
 const ordering=[1,0,2,3,4,5,6,7,8,9,10,11,12,13]
 for(const index of ordering){
  const [category,name,hp,damage,slug]=targets[index]
  if(!groups.has(category)){
   const section=el('section',forecast,'','raid-target-group');el('h4',section,category)
   groups.set(category,el('div',section,'','raid-target-grid'))
  }
  const item=el('details',groups.get(category),'','raid-target')
  const summary=el('summary',item,'','raid-target-summary')
  raidImage(summary,raidTargets[index],category==='Стены'?'▥':category==='Двери и люки'?'▣':'◇')
  const label=el('div',summary,'','raid-target-label');el('b',label,name);el('small',label,hp+' HP')
  const result=el('div',summary,'','raid-target-result'),count=el('strong',result,'0'),comment=el('small',result)
  const bar=el('progress',summary,'','raid-damage');bar.max=100;bar.value=0;bar.setAttribute('aria-label','Урон по следующей цели: '+name)
  const detail=el('div',item,'','raid-target-detail')
  const remainder=el('p',detail),neighbor=el('p',detail,'','raid-neighbor')
  const table=el('div',detail,'','raid-methods'),needed=[]
  for(const [i,n] of names.entries()){
   const r=el('div',table);el('span',r,n)
   needed.push(el('b',r))
   const b=btn(r,'На 1 цель',()=>{inputs.forEach((v,j)=>v.value=j===i?plan(index,single(-1,0)).single[i]:0);draw()})
   b.title='Заменить инвентарь количеством для одной цели'
  }
  const link=el('a',detail,'Таблица урона RustClash');link.href=raidWiki+(category==='Стены'?'building/':'item/')+slug
  link.target='_blank';link.rel='noopener noreferrer'
  cards.push({index,item,count,comment,bar,remainder,neighbor,needed})
 }
 const notes=el('details',wrap,'','raid-expand')
 el('summary',notes,'Методика расчёта и источники')
 el('p',notes,'Rust PC, vanilla: прочная сторона, прямые попадания, Assault Rifle без модификаторов, прикреплённая бобовка. Урон рассчитан в порядке инвентаря, без переноса избыточного урона. Суммарный урон зависит от материала цели. Сплеш — отдельная оценка для второй такой же цели. 40mm HE учитываются как лут; разрывные патроны крафтятся парами. Значения справочные, не учитывают осечки или параметры modded-сервера.')
 const attribution=el('a',notes,'RustClash Wiki · данные и миниатюры');attribution.href=raidWiki+'group=itemlist';attribution.target='_blank';attribution.rel='noopener noreferrer'
 function draw(){
  const q=inputs.map(v=>clamp(v.value)),n=q.reduce((a,b)=>a+b,0),resources=craft(q)
  sulfur.textContent=fmt(resources.Сера);total.textContent=fmt(n)
  empty.hidden=n>0;splashSettings.hidden=!splash.checked
  resourceGrid.replaceChildren()
  for(const [key,value] of Object.entries(resources)){const x=el('div',resourceGrid);el('small',x,key);el('b',x,fmt(value))}
  let available=0
  for(const c of cards){
   const {index,item,count,comment,bar,remainder,neighbor,needed}=c
   const [,,hp,damage]=targets[index],p=plan(index,q),pct=(hp-p.left)/hp*100
   available+=Number(p.count>0)
   count.textContent=fmt(p.count);item.classList.toggle('can-break',p.count>0)
   comment.textContent=pct>0?'+'+fmt(pct)+'% следующей':p.count?'Полностью':'Нет урона'
   bar.value=pct
   remainder.textContent='Осталось '+fmt(p.left)+' / '+fmt(hp)+' HP'+(p.count?' у следующей цели':'')
   neighbor.hidden=!splash.checked
   neighbor.textContent='Сплеш · ≈ '+fmt(Math.min(hp,q[1]*damage[1]*clamp(percent.value,100)/100)/hp*100)+'% урона соседней цели'
   needed.forEach((out,i)=>out.textContent='+'+fmt(p.need[i])+' шт.')
  }
  possible.textContent=available+' / '+targets.length
 }
 draw()
}
function rustTools(){
 page('BUNKER / RUST PC','Калькулятор рейда')
 main.classList.add('rust-tools-page')
 raidForecast(main)
 el('a',main,'Мои серверы — мониторинг и вайпы','button').href='/servers'
}
