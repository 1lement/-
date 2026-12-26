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

function rustTools(){
 const {names,targets,clamp,craft,plan}=raid07
 page('BUNKER / RUST PC','Калькулятор рейда')
 main.classList.add('rust-tools-page')
 const fmt=n=>n.toLocaleString('ru',{maximumFractionDigits:4})
 const only=(i,n)=>names.map((_,j)=>i===j?n:0)
 const cost=(i,n)=>i===4?'Лут':fmt(craft(only(i,n)).Сера)+' серы'
 const columns=el('div',main,'','raid07')
 const inv=el('section',columns,'','card'), forecast=el('section',columns,'','card')
 const row=root=>el('div',root,'','rline')
 const button=(root,text,fn)=>{const b=el('button',root,text,'button secondary');b.type='button';b.onclick=fn;return b}
 const title=row(inv)
 el('h3',title,'Инвентарь')
 button(title,'Очистить',()=>{splash.checked=false;percent.value=0;set(only(-1,0))})
 const icons=['M3 6h18v13H3zM7 6v13M17 6v13M9 10h6v5H9z','M5 15 16 4l5-1-1 5L9 19zM5 15v-5l5 0M9 19h5v-5M3 21l3-3','M3 8h18v12H3zM8 8V5h8v3M3 11l9 4 9-4M12 13v5','M5 20V9l3-6 3 6v11zM14 20V9l2-5 3 5v11zM5 16h6M14 16h5','M6 20V9a6 6 0 0 1 12 0v11zM6 10h12M4 20h16','M5 8h14v13H5zM5 11h14M5 18h14M12 8V5l4-3']
 function icon(root,d){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path')
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');path.setAttribute('d',d);svg.append(path);root.append(svg)
 }
 const inputs=names.map((name,i)=>{
  const line=row(inv);icon(line,icons[i])
  const label=el('div',line,'','rname');el('b',label,name);el('small',label,i===3?'50 серы за пару':cost(i,1))
  const step=el('div',line,'','rstep')
  const change=d=>{input.value=clamp(+input.value+d);draw()}
  button(step,'−',()=>change(-1)).setAttribute('aria-label','Убавить '+name)
  const input=el('input',step,'')
  input.type='text';input.inputMode='numeric';input.value=0;input.setAttribute('aria-label',name)
  input.oninput=()=>{if(input.value!=='')input.value=clamp(input.value);draw()}
  input.onblur=()=>{input.value=clamp(input.value)}
  button(step,'+',()=>change(1)).setAttribute('aria-label','Добавить '+name)
  return input
 })
 const resources=el('div',inv,'','rstats')
 el('p',inv,'Крафт с нуля. Сера уже включает порох, уголь нужен для его изготовления. Разрывные патроны создаются парами. 40mm HE учитываются отдельно.')
 const head=row(forecast)
 icon(head,'M2 4h20v16H2zM2 12h20M12 4v8M7 12v8M17 12v8')
 const select=el('select',head,'');select.setAttribute('aria-label','Цель')
 let group
 targets.forEach(([category,name],i)=>{
  if(group?.label!==category){group=el('optgroup',select,'');group.label=category}
  el('option',group,name).value=i
 })
 select.onchange=draw
 const result=el('div',forecast,'','rresult');result.setAttribute('aria-live','polite')
 const label=el('label',forecast,' Сплеш ракет по соседней цели','check')
 const splash=document.createElement('input');splash.type='checkbox';label.prepend(splash);splash.onchange=draw
 const extra=el('div',forecast,'')
 const percent=el('input',el('label',extra,'Доля урона от каждой ракеты, % '),'')
 Object.assign(percent,{type:'number',min:0,max:100,value:0})
 percent.oninput=()=>{if(percent.value!=='')percent.value=clamp(percent.value,100);draw()}
 const secondary=el('p',extra,'')
 el('h3',forecast,'Сравнение способов')
 el('small',forecast,'Выберите способ, чтобы заменить инвентарь набором для одной целой цели.')
 const table=el('div',forecast,'','rtable')
 const note=el('p',forecast,'')
 const details=el('details',main,'','card')
 el('summary',details,'Методика и источники · 26.12.2026')
 el('p',details,'Rust PC, прочная сторона, прямые попадания, Assault Rifle без модификаторов, прикреплённая бобовка. Урон взят из таблиц RustClash. Расход идёт сверху вниз, без переноса избыточного урона. Это один сценарий, другие порядки могут дать иной результат.')
 el('p',details,'Для сплеша задайте предполагаемую долю от всех ракет по второй такой же цели. Расстояния, укрытия, осечки и настройки сервера не моделируются. Значения справочные, без проверки в игре. В Steam для двери МВК указано 56 бобовок, здесь при 1000 HP требуется 69. iRust использован для сравнения интерфейса.')
 const source=el('a',details,'')
 for(const [text,url] of [['Рецепты','https://wiki.rustclash.com/item/explosives'],['Steam','https://steamcommunity.com/sharedfiles/filedetails/?id=2984714948'],['iRust','https://irust.ru/boom-calculator']])el('a',details,text).href=url
 el('a',main,'Мои серверы — мониторинг и вайпы','button').href='/servers'
 function set(q){inputs.forEach((v,i)=>v.value=q[i]);draw()}
 function draw(){
  const q=inputs.map(v=>clamp(v.value)),index=+select.value
  const [category,name,hp,damage,slug]=targets[index],p=plan(index,q)
  source.href='https://wiki.rustclash.com/'+(category==='Стены'?'building/':'item/')+slug
  source.textContent='Урон · '+name
  resources.replaceChildren()
  Object.entries(craft(q)).forEach(([key,n],i)=>{
   if(i>1&&!n)return
   const box=el('div',resources,'');el('small',box,key);el('strong',box,fmt(n))
  })
  if(q[3]%2)el('small',resources,'Запас после крафта · 1 патрон')
  result.replaceChildren()
  el('strong',result,p.total?'Разрушено · '+fmt(p.count):'Добавьте предметы в инвентарь')
  el('div',result,'Суммарный урон до потерь · '+fmt(p.total))
  el('div',result,(p.count?'Следующая цель':'Остаток')+' · '+fmt(p.left)+' / '+hp+' HP')
  const bar=el('progress',result,'');bar.max=hp;bar.value=p.left;bar.setAttribute('aria-label','Осталось HP')
  extra.hidden=!splash.checked
  const loss=Math.min(hp,q[1]*damage[1]*clamp(percent.value,100)/100)
  secondary.textContent='Соседняя цель · ≈ '+fmt(hp-loss)+' HP. Задайте долю вручную с учётом расстояния и укрытий.'
  table.replaceChildren()
  for(const text of ['Предмет','Урон','На целую','Добить'])el('small',table,text)
  names.forEach((n,i)=>{
   button(table,n,()=>set(only(i,p.single[i])))
   el('div',table,fmt(damage[i]))
   const full=el('div',table,fmt(p.single[i])+' шт.');el('small',full,cost(i,p.single[i]))
   el('b',table,'+'+p.need[i])
  })
  note.textContent='«Добить» — сколько добавить одним способом для '+(p.count?'следующей':'текущей')+' цели. Порядок расхода совпадает со списком слева или сверху.'
 }
 draw()
}
