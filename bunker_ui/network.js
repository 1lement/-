/* Guild readiness and explicitly public player advertisements. */
const networkRegions=['EU','RU/CIS','NA','SA','ASIA','OCE','OTHER'],networkStyles=['Vanilla','x2','x3','x5+','Modded','Other'];
function networkSelect(root,label,values,initial='',all=false){
 const field=el('select',el('label',root,label));if(all)field.add(new Option('Все',''));for(const v of values)field.add(new Option(v,v));field.value=initial|| (all?'':values[0]);return field;
}
function networkButton(root,text,callback){const b=el('button',root,text,'button');b.type='button';b.onclick=async()=>{b.disabled=true;try{await callback()}catch(e){toast(e.message)}finally{b.disabled=false}};return b}
async function playerDirectory(){
 page('BUNKER WORLD','Игроки ищут клан')
 el('p',main,'Анкета видна всем 24 часа с последнего сохранения. Часы в Rust игроки указывают сами.')
 const until=p=>'До '+new Date(p.expires*1000).toLocaleString('ru',{day:'numeric',month:'long',hour:'2-digit',minute:'2-digit'})
 const editor=el('details',main,'','card');el('summary',editor,'Моя анкета');
 try{
  const d=await api('player-ad',{}),p=d.profile||{};
  const name=inputField(editor,'Игровое имя','text',60);name.value=p.name||d.name;
  const contact=inputField(editor,'Публичный username Discord','text',32);contact.value=p.contact||'';
  const region=networkSelect(editor,'Регион',networkRegions,p.region),playstyle=networkSelect(editor,'Тип сервера',networkStyles,p.playstyle);
  const hours=inputField(editor,'Часы Rust (самооценка)','number',6);hours.min=0;hours.max=100000;hours.value=p.hours??0;
  const bio=inputField(editor,'О себе','textarea',500,false);bio.value=p.bio||'';
  const consent=el('input',el('label',editor,'Согласен на публичный показ всех полей анкеты','check'));consent.type='checkbox';
  const status=el('p',editor);status.setAttribute('role','status')
  let timer
  function reflect(result){
   clearTimeout(timer)
   const ad=result.profile
   remove.hidden=!ad
   save.textContent=ad?'Обновить на 24 часа':'Опубликовать на 24 часа'
   status.textContent=ad?until(ad):'Нет активной анкеты'
   consent.checked=false
   if(ad)timer=setTimeout(()=>reflect({}),Math.max(0,(ad.expires-result.now)*1000))
  }
  const save=networkButton(editor,'Опубликовать',async()=>{
   if(!consent.checked)throw Error('Подтвердите публикацию.')
   if(![name,contact,hours].every(f=>f.reportValidity()))return
   remove.disabled=true
   try{
    reflect(await api('player-ad',{op:'save',name:name.value.trim(),contact:contact.value.trim(),region:region.value,playstyle:playstyle.value,hours:Number(hours.value),bio:bio.value,consent:true}))
    toast('Анкета опубликована')
   }finally{remove.disabled=false}
   await load(0)
  })
  const remove=networkButton(editor,'Удалить анкету',async()=>{
   if(!confirm('Удалить анкету из каталога?'))return
   save.disabled=true
   try{reflect(await api('player-ad',{op:'delete'}));toast('Анкета удалена')}finally{save.disabled=false}
   await load(0)
  })
  reflect(d)
 }catch(e){if(e.message==='401'||e.message==='403')el('a',editor,'Войти через Discord','button').href='/oauth/start';else el('p',editor,'Не удалось загрузить анкету.')}
 const filters=el('div',main,'','card'),search=inputField(filters,'Поиск игроков','search',100,false),region=networkSelect(filters,'Регион',networkRegions,'',true),style=networkSelect(filters,'Тип сервера',networkStyles,'',true),list=el('div',main,'','grid');
 let seq=0;
 const nav=el('div',main,'','actions'),summary=el('p',main)
 summary.setAttribute('role','status')
 let expiry
 async function load(offset){
  const id=++seq
  const data=await api('players',{search:search.value.trim(),region:region.value,playstyle:style.value,offset})
  if(id!==seq)return
  clearTimeout(expiry)
  list.replaceChildren();nav.replaceChildren()
  if(offset&&!data.items.length)return load(0)
  summary.textContent=data.items.length?'Показаны '+(offset+1)+'–'+(offset+data.items.length):'Нет подходящих анкет.'
  for(const p of data.items){
   const c=el('article',list,'','card')
   el('small',c,until(p));el('h3',c,p.name)
   el('p',c,p.region+' · '+p.playstyle+' · '+p.hours+' ч.')
   if(p.bio)el('p',c,p.bio)
   el('p',c,'Discord: '+p.contact)
   networkButton(c,'Скопировать Discord',async()=>{await navigator.clipboard.writeText(p.contact);toast('Скопировано')})
  }
  if(offset)networkButton(nav,'Назад',()=>load(offset-30))
  if(data.more)networkButton(nav,'Далее',()=>load(offset+30))
  if(data.items.length){
   const first=Math.min(...data.items.map(p=>p.expires))
   expiry=setTimeout(()=>{
    list.replaceChildren();summary.textContent='Обновляем список…'
    load(offset).catch(()=>{summary.textContent='Не удалось обновить список. Нажмите «Найти».'})
   },Math.max(0,(first-data.now)*1000)+50)
  }
 }
 const find=networkButton(filters,'Найти',()=>load(0))
 search.onkeydown=e=>{if(e.key==='Enter')find.click()}
 networkButton(filters,'Сбросить',()=>{search.value=region.value=style.value='';return load(0)})
 await load(0)
}
async function wipeCenter(root,gid){
 root.addEventListener('input',e=>e.stopPropagation());root.addEventListener('change',e=>e.stopPropagation());
 const labels={yes:'Готов',maybe:'Под вопросом',no:'Не смогу'},roles=['Комбатер','Билдер','Электрик','Пилот','Универсал'];
 async function draw(){const d=await api('wipe-ready',{gid});root.replaceChildren();el('h3',root,'WIPE CENTER');if(!d.wipe||d.wipe*1000<=Date.now()){el('p',root,'Предстоящий вайп не назначен. Владелец задаёт дату в разделе Rust и вайпы.');return}
 el('p',root,new Date(d.wipe*1000).toLocaleString('ru'));const timer=el('strong',root);const update=()=>{const n=Math.max(0,Math.floor((d.wipe*1000-Date.now())/1000));timer.textContent=Math.floor(n/86400)+' д '+Math.floor(n/3600)%24+' ч '+Math.floor(n/60)%60+' мин'};update();
 const clock=setInterval(()=>{if(!timer.isConnected){clearInterval(clock);return}if(!document.hidden)update()},30000);
 for(const [k,v] of Object.entries(d.counts))el('p',root,labels[k]+': '+v);for(const [k,v] of Object.entries(d.roles))if(v)el('p',root,k+': '+v);
 const role=networkSelect(root,'Моя роль',roles,d.mine?.role);for(const [k,v] of Object.entries(labels))networkButton(root,v,async()=>{await api('wipe-ready',{gid,op:'respond',wipe:d.wipe,status:k,role:role.value});await draw()});if(d.mine)el('p',root,'Ваш ответ: '+labels[d.mine.status]);
 if(d.servers?.length){el('h4',root,'Голосование за игровой сервер');for(const s of d.servers){networkButton(root,(s.id===d.my_vote?'✓ ':'')+s.name+' · '+s.votes,async()=>{await api('wipe-ready',{gid,op:'vote',wipe:d.wipe,server:s.id});await draw()})}}
 if(d.roster){const section=el('details',root);el('summary',section,'Готовность участников');for(const r of d.roster)el('p',section,r.name+' · '+r.role+' · '+labels[r.status])}}
 await draw();
}
function rustTools(){
 page('BUNKER / RUST','Boom Calculator');main.classList.add('rust-tools-page');el('p',main,'Введите свой инвентарь, чтобы увидеть стоимость крафта, общий урон и прогноз разрушений. Значения рассчитаны для Rust PC и вынесены в понятную карточку.');
 const tools=[['c4','C4',2200,60,2200],['rocket','Ракета',1400,10,1400],['satchel','Сатчель',480,475,480],['explo','Разрывные 5.56',25,20,25],['he','40mm HE',240,30,240],['beancan','Бобовка',120,15,120]];
 const targets=[['Деревянная стена',3,100],['Каменная стена',10,500],['Металлическая стена',23,1000],['Бронированная стена',46,2000],['Деревянная дверь',2,200],['Металлическая дверь',4,250],['Гаражная дверь',9,600],['Бронедверь',15,800]];
 const inventory={};
 const totals=el('section',main,'','card');const metrics=el('div',totals,'','calc-metrics');
 for(const [label,value] of [['Стоимость крафта','0 серы'],['Общий урон','0'],['TNT','0 предметов']]){const m=el('div',metrics,'','calc-metric');el('small',m,label);el('strong',m,value)}
 const inv=el('section',main,'','card');el('div',inv,'ИНВЕНТАРЬ РЕЙДЕРА','eyebrow');const clear=networkButton(inv,'Очистить',()=>{for(const t of tools)inventory[t[0]]=0;draw()});clear.className+=' secondary';const grid=el('div',inv,'','calc-grid');
 function draw(){
  let cost=0,damage=0,count=0;grid.replaceChildren();
  for(const [key,name,craft,dmg] of tools){const n=inventory[key]||0;cost+=n*craft;damage+=n*dmg;count+=n;const card=el('div',grid,'','calc-item');el('b',card,name);el('small',card,craft.toLocaleString('ru')+' серы · '+dmg.toLocaleString('ru')+' урона');const row=el('div',card,'','calc-stepper');networkButton(row,'−',()=>{inventory[key]=Math.max(0,(inventory[key]||0)-1);draw()});const value=el('output',row,String(n));value.setAttribute('aria-live','polite');networkButton(row,'+',()=>{inventory[key]=Math.min(999,(inventory[key]||0)+1);draw()})}
  metrics.children[0].querySelector('strong').textContent=cost.toLocaleString('ru')+' серы';metrics.children[1].querySelector('strong').textContent=damage.toLocaleString('ru');metrics.children[2].querySelector('strong').textContent=count+' предметов';
  forecast.replaceChildren();el('div',forecast,'ПРОГНОЗ РАЗРУШЕНИЙ','eyebrow');el('p',forecast,'С учётом сплеша: '+(splash.checked?'Да':'Нет'));if(!count){el('p',forecast,'Инвентарь пуст. Добавьте взрывчатку слева.');return}for(const [name,need,hp] of targets){const possible=Math.floor(damage*(splash.checked?1.15:1)/(need*100));if(possible>0){const row=el('div',forecast,'','calc-result');el('b',row,name);el('span',row,'до '+possible+' шт. · '+(need*100).toLocaleString('ru')+' урона на объект')}}
 }
 const forecast=el('section',main,'','card');const splash=el('input',el('label',forecast,'С учитывать сплеш','check'));splash.type='checkbox';splash.checked=false;draw();splash.onchange=draw;el('a',main,'Мои серверы — мониторинг и вайпы','button').href='/servers';
}
async function systemHealth(root){const d=await api('system-health',{});root.replaceChildren();el('h3',root,'SYSTEM HEALTH');for(const [k,v] of [['Discord Gateway',d.discord?'Готов':'Не готов'],['База доступа',d.database?'Доступна':'Ошибка'],['Заявки без ЛС',d.pending_dm],['Из них с ошибкой',d.dm_errors],['Серверы / загруженные',d.guilds+' / '+d.loaded]])el('p',root,k+' · '+v);networkButton(root,'Обновить',()=>systemHealth(root))}
async function playerModeration(root){const list=el('div',root);async function draw(){const d=await api('player-moderate',{});list.replaceChildren();if(!d.items.length)el('p',list,'Нет анкет.');for(const p of d.items){const row=el('div',list,'','card');el('b',row,p.name+' · '+p.region);el('p',row,p.bio);el('p',row,p.contact);networkButton(row,'Скрыть анкету',async()=>{if(!confirm('Удалить публичную анкету?'))return;await api('player-moderate',{op:'remove',uid:p.uid});await draw()})}}await draw()}
async function panelStyleEditor(root,gid){
 root.addEventListener('input',e=>e.stopPropagation());root.addEventListener('change',e=>e.stopPropagation());
 let data=await api('panel-style',{gid});
 el('h3',root,'BUNKER STUDIO / PRO');el('p',root,'Сохраняются действия кнопок и живые показатели. Панель набора редактируется отдельно, чтобы статус набора всегда был верным.');
 const choose=el('select',el('label',root,'Панель'));for(const [k,v] of Object.entries(data.panels))choose.add(new Option(v[0],k));const editor=el('div',root);
 function draw(){editor.replaceChildren();const key=choose.value,p=data.settings[key]||{};
 const title=inputField(editor,'Заголовок (пусто — стандартный)','text',60,false);title.value=p.title||'';
 const desc=inputField(editor,'Дополнительная строка','textarea',160,false);desc.value=p.description||'';
 const color=inputField(editor,'Цвет #RRGGBB (пусто — стандартный)','text',7,false);color.value=p.color||'';
 const mode=el('select',el('label',editor,'Режим'));for(const [k,v] of [['inherit','Как в общих настройках'],['gif','GIF'],['text','Текст']])mode.add(new Option(v,k));mode.value=p.motion||'inherit';
 const list=el('div',editor,'','card');el('h4',list,'Кнопки — подписи и порядок');let order=[...(p.order||[]),...data.panels[key][1].filter(k=>!(p.order||[]).includes(k))];const labels={...p.labels};
 function buttons(){list.querySelectorAll('.panel-button-option').forEach(n=>n.remove());for(const [i,k] of order.entries()){const row=el('div',list,'','panel-button-option');const f=inputField(row,k,'text',60,false);f.value=labels[k]||'';f.oninput=()=>labels[k]=f.value;for(const [delta,text] of [[-1,'↑'],[1,'↓']]){const btn=networkButton(row,text,()=>{[order[i],order[i+delta]]=[order[i+delta],order[i]];buttons()});btn.disabled=i+delta<0||i+delta>=order.length}}}buttons();
 const media=el('input',el('label',editor,'Свой PNG/GIF — 350×350, до 24 кадров и 256 КБ'));media.type='file';media.accept='image/png,image/gif';const clear=el('input',el('label',editor,p.has_media?'Удалить сохранённое изображение':'Использовать штатную анимацию','check'));clear.type='checkbox';
 const preview=el('section',editor,'','card');el('small',preview,'ПРЕДПРОСМОТР ТЕКСТА');const h=el('h3',preview);const copy=el('p',preview);const asset=el('canvas',preview);asset.width=128;asset.height=128;asset.hidden=true;const labelPreview=el('p',preview);function refresh(){h.textContent=title.value||data.panels[key][0];copy.textContent=desc.value||'Живые показатели остаются на карточке';preview.style.borderColor=/^#[0-9a-f]{6}$/i.test(color.value)?color.value:'';labelPreview.textContent=Object.values(labels).filter(Boolean).join(' · ')}editor.addEventListener('input',refresh);refresh();
 media.onchange=async()=>{const f=media.files[0];if(!f)return;if(f.size>262144){media.value='';return toast('Файл слишком большой.')}try{const image=await createImageBitmap(f);if(Math.max(image.width,image.height)>350){image.close();media.value='';return toast('Максимальный размер — 350×350.')}asset.hidden=false;const ctx=asset.getContext('2d');ctx.clearRect(0,0,128,128);ctx.drawImage(image,0,0,128,128);image.close()}catch{asset.hidden=true}};
 async function save(op){const value={title:title.value,description:desc.value,color:color.value,motion:mode.value,labels,order,clear_media:clear.checked};if(op==='save'&&media.files[0]){const bytes=new Uint8Array(await media.files[0].arrayBuffer());if(bytes.length>262144)throw Error('До 256 КБ.');let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));value.media=btoa(binary)}data=await api('panel-style',{gid,key,op,rev:data.rev,value});root.dispatchEvent(new CustomEvent('revision',{bubbles:true,detail:data.rev}));draw();toast('Оформление сохранено. Панель Discord обновится автоматически.')}
 networkButton(editor,'Сохранить',()=>save('save'));networkButton(editor,'Сбросить',()=>save('reset'));const undo=networkButton(editor,'Предыдущий вариант',()=>save('undo'));undo.disabled=!data.undo.includes(key);
 }choose.onchange=draw;draw();
}
