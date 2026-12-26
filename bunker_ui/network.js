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
 filters.classList.add('filters06')
 let seq=0;
 const nav=el('div',main,'','actions'),summary=el('p',main,'','state06')
 summary.setAttribute('role','status')
 let expiry
 async function load(offset){
  const id=++seq
  summary.textContent='Загружаем анкеты…'
  let data
  try{data=await api('players',{search:search.value.trim(),region:region.value,playstyle:style.value,offset})}
  catch{
   if(id!==seq)return
   summary.textContent='Не удалось обновить список. '
   networkButton(summary,'Повторить',()=>load(offset))
   return
  }
  if(id!==seq)return
  clearTimeout(expiry)
  list.replaceChildren();nav.replaceChildren()
  if(offset&&!data.items.length)return load(0)
  summary.textContent=data.items.length?'Показаны '+(offset+1)+'–'+(offset+data.items.length):
   search.value||region.value||style.value?'Нет подходящих анкет. Сбросьте фильтры или измените поиск.':'Открытых анкет пока нет. Добавьте свою в разделе «Моя анкета».'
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
async function card08(root,gid,member=''){
 const draw=async d=>{
  root.replaceChildren()
  el('h3',root,d.name+' · Discord '+d.id)
  for(const [label,value] of [
   ['Вступление',d.joined?new Date(d.joined*1000).toLocaleDateString('ru'):null],
   ['Статус',({online:'В сети',offline:'Не в сети',idle:'Отошёл',dnd:'Не беспокоить'})[d.status]],
   ['Роли',d.roles.join(', ')],['Специализации',d.jobs.join(', ')],
   ['Steam',d.steam?d.steam+(d.verified?' · подтверждён':' · без подтверждения'):null],
   ['Активность',d.messages+' сообщ. · '+d.minutes+' мин в голосовых'],
   ['Явка',d.attended+' из '+d.events+' завершённых сборов по приглашению'],
   ['Антирейды с зачётом',d.alarms],['Турниры с регистрацией',d.cups],
   ['Готовность к вайпам',d.wipes+' · '+(d.professions.join(', ')||'Роль не выбрана')]
  ])el('p',root,label+' · '+(value??'Нет данных'))
  if(d.self&&!d.verified){
   const steam=el('input',el('label',root,'SteamID64 · виден штабу'));steam.maxLength=17;steam.value=d.steam||''
   networkButton(root,'Сохранить SteamID',async()=>draw(await api('wipe-ready',{gid,op:'steam08',steam:steam.value})))
  }
  if(d.internal){
   const box=el('details',root);el('summary',box,'Внутренние данные · только администрация')
   el('p',box,d.internal.note||'Заметок нет')
   if(!d.internal.discipline.length)el('p',box,'Дисциплинарных записей нет')
   for(const z of d.internal.discipline)el('p',box,new Date(z.at*1000).toLocaleDateString('ru')+' · '+({warn:'Предупреждение',mute:'Тайм-аут',voicemute:'Мут в голосовых',ban:'Бан',kick:'Исключение'}[z.kind]||z.kind)+' · '+z.reason+(z.active&&(!z.end||z.end*1000>Date.now())?' · действует':''))
  }
 }
 await draw(await api('wipe-ready',{gid,op:'card',member}))
}
function plan08(root,d,gid,draw,onSaved){
 const fields={server:'Игровой сервер',description:'Описание',lineup:'Стартовый состав',duties:'Обязанности',plan:'План развития',farm:'Цели фарма',priority:'Приоритеты',tasks:'Задачи'}
 const show=(host,p)=>{
  for(const [k,label] of Object.entries(fields))if(p[k]){
   const line=el('p',host,label+' · '+p[k]);line.style.whiteSpace='pre-wrap';line.style.overflowWrap='anywhere'
  }
  const bar=el('progress',host);bar.max=100;bar.value=p.progress||0;bar.setAttribute('aria-label','Выполнено')
  el('small',host,' Выполнено · '+bar.value+'%')
 }
 if(d.wipe)show(root,d.plan)
 const archive=el('details',root,'','fold')
 el('summary',archive,'Архив за год · '+d.history.length)
 if(!d.history.length)el('p',archive,'Завершённых вайпов пока нет.')
 for(const h of d.history){
  const box=el('details',archive)
  el('summary',box,new Date(h.wipe*1000).toLocaleDateString('ru')+' · '+(h.plan.server||'Без названия'))
  el('p',box,'Готовы · '+h.counts.yes+' / Под вопросом · '+h.counts.maybe+' / Пропустят · '+h.counts.no)
  show(box,h.plan)
 }
 if(!d.roster)return
 const edit=el('details',root,'','fold')
 el('summary',edit,d.wipe?'Изменить план':'Назначить вайп')
 const date=el('input',el('label',edit,'Начало по местному времени'));date.type='datetime-local'
 if(d.wipe){const t=new Date(d.wipe*1000);date.value=new Date(+t-t.getTimezoneOffset()*60000).toISOString().slice(0,16);date.disabled=true}
 const inputs={}
 for(const [k,label] of Object.entries(fields)){
  const input=el(k==='server'?'input':'textarea',el('label',edit,label))
  input.value=d.plan[k]||'';inputs[k]=input
 }
 const progress=el('input',el('label',edit,'Прогресс, %'));Object.assign(progress,{type:'number',min:0,max:100,value:d.plan.progress||0})
 async function save(op){
  if(op==='finish'&&!confirm('Завершить вайп и перенести план в архив? Настройки Discord сохранятся.'))return
  const values=Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,v.value]))
  const next=await api('wipe-ready',{gid,op,revision:d.revision,wipe:d.wipe,date:d.wipe||Date.parse(date.value)/1000,confirm:op==='finish',progress:progress.valueAsNumber,...values})
  onSaved?.(next);await draw(next)
 }
 networkButton(edit,'Сохранить план',()=>save('plan'))
 if(!d.wipe&&d.history.length)networkButton(edit,'Копировать последний план на выбранную дату',()=>save('copy'))
 if(d.wipe)networkButton(root,'Завершить вайп',()=>save('finish'))
}
async function wipeCenter(root,gid,onSaved){
 root.addEventListener('input',e=>e.stopPropagation());root.addEventListener('change',e=>e.stopPropagation());
 const labels={yes:'Готов',maybe:'Под вопросом',no:'Не смогу'}
 async function draw(next){
 const d=next||await api('wipe-ready',{gid});root.replaceChildren();el('h3',root,'WIPE CENTER')
 plan08(root,d,gid,draw,onSaved)
 if(!d.wipe){el('p',root,'Нет активного вайпа.');return}
 if(d.wipe*1000<=Date.now()){
  el('p',root,'Вайп начался · '+new Date(d.wipe*1000).toLocaleString('ru')+' · регистрация закрыта')
  for(const [k,v] of Object.entries(d.counts))el('p',root,labels[k]+' · '+v)
  for(const r of d.roster||[])el('p',root,r.name+' · '+r.role+' · '+labels[r.status])
  return
 }
 el('p',root,new Date(d.wipe*1000).toLocaleString('ru'));const timer=el('strong',root);const update=()=>{const n=Math.max(0,Math.floor((d.wipe*1000-Date.now())/1000));timer.textContent=Math.floor(n/86400)+' д '+Math.floor(n/3600)%24+' ч '+Math.floor(n/60)%60+' мин'};update();
 const clock=setInterval(()=>{if(!timer.isConnected){clearInterval(clock);return}if(!document.hidden)update()},30000);
 for(const [k,v] of Object.entries(d.counts))el('p',root,labels[k]+': '+v);for(const [k,v] of Object.entries(d.roles))if(v)el('p',root,k+': '+v);
 const role=networkSelect(root,'Моя роль',d.professions,d.mine?.role);for(const [k,v] of Object.entries(labels))networkButton(root,v,async()=>{await api('wipe-ready',{gid,op:'respond',wipe:d.wipe,status:k,role:role.value});await draw()});if(d.mine)el('p',root,'Ваш ответ: '+labels[d.mine.status]);
 if(d.servers?.length){el('h4',root,'Голосование за игровой сервер');for(const s of d.servers){networkButton(root,(s.id===d.my_vote?'✓ ':'')+s.name+' · '+s.votes,async()=>{await api('wipe-ready',{gid,op:'vote',wipe:d.wipe,server:s.id});await draw()})}}
 if(d.roster){const section=el('details',root);el('summary',section,'Готовность участников');for(const r of d.roster)el('p',section,r.name+' · '+r.role+' · '+labels[r.status])}}
 await draw();
}
async function systemHealth(root){const d=await api('system-health',{});root.replaceChildren();el('h3',root,'SYSTEM HEALTH');for(const [k,v] of [['Discord Gateway',d.discord?'Готов':'Не готов'],['База доступа',d.database?'Доступна':'Ошибка'],['Заявки без ЛС',d.pending_dm],['Из них с ошибкой',d.dm_errors],['Серверы / загруженные',d.guilds+' / '+d.loaded]])el('p',root,k+' · '+v);networkButton(root,'Обновить',()=>systemHealth(root))}
async function playerModeration(root){const list=el('div',root);async function draw(){const d=await api('player-moderate',{});list.replaceChildren();if(!d.items.length)el('p',list,'Нет анкет.');for(const p of d.items){const row=el('div',list,'','card');el('b',row,p.name+' · '+p.region);el('p',row,p.bio);el('p',row,p.contact);networkButton(row,'Скрыть анкету',async()=>{if(!confirm('Удалить публичную анкету?'))return;await api('player-moderate',{op:'remove',uid:p.uid});await draw()})}}await draw()}
async function panelStyleEditor(root,gid){
 root.addEventListener('input',e=>e.stopPropagation());root.addEventListener('change',e=>e.stopPropagation());
 let data=await api('panel-style',{gid});
 el('h3',root,'BUNKER STUDIO / PRO');el('p',root,'Сохраняются действия кнопок и живые показатели. Панель набора редактируется отдельно, чтобы статус набора всегда был верным.');
 const choose=el('select',el('label',root,'Панель'));for(const [k,v] of Object.entries(data.panels))choose.add(new Option(v[0],k));const editor=el('div',root);
 function draw(){editor.replaceChildren();const key=choose.value,p=data.settings[key]||{};
 const target=data.channels[key],hq=key==='управление';
 const hidden=new Set(p.hidden||[]),headings={...p.headings},required=new Set(data.required[key]);
 const defaults=data.defaults[key]||{},inactive=new Set(hq?data.unavailable:[]);
 el('p',editor,(target.name?'Канал #'+target.name:'Канал не привязан')+(target.enabled?'':' · Раздел выключен'));
 el('small',editor,'Канал меняется в разделе привязок через /setup. Видимость действий не меняет права участников.');
 if(hq)for(const [id,[name]] of Object.entries(data.groups)){
   const f=inputField(editor,'Название списка «'+name+'»','text',60,false);
   f.placeholder=name;f.value=headings[id]||'';f.oninput=()=>headings[id]=f.value;
 }
 const title=inputField(editor,'Заголовок (пусто — стандартный)','text',60,false);title.value=p.title||'';
 const desc=inputField(editor,'Дополнительная строка','textarea',160,false);desc.value=p.description||'';
 const color=inputField(editor,'Цвет #RRGGBB (пусто — стандартный)','text',7,false);color.value=p.color||'';
 const mode=el('select',el('label',editor,'Режим'));for(const [k,v] of [['inherit','Как в общих настройках'],['gif','GIF'],['text','Текст']])mode.add(new Option(v,k));mode.value=p.motion||'inherit';
 const list=el('div',editor,'','card');el('h4',list,'Действия · названия, видимость и порядок');let order=[...(p.order||[]),...data.panels[key][1].filter(k=>!(p.order||[]).includes(k))];const labels={...p.labels};
 function section(k){return hq?Object.keys(data.groups).find(id=>data.groups[id][1].includes(k))||'alarm':'all'}
 function buttons(){
   list.querySelectorAll('.panel-button-option').forEach(n=>n.remove());
   for(const id of (hq?['alarm',...Object.keys(data.groups)]:['all'])){
     const keys=order.filter(k=>section(k)===id);
     if(hq)el('h4',list,data.groups[id]?.[0]||'Срочное действие','panel-button-option');
     for(const [i,k] of keys.entries()){
       const row=el('div',list,'','panel-button-option');
       const f=inputField(row,(defaults[k]||k)+(inactive.has(k)?' · модуль отключён':''),'text',60,false);
       f.placeholder=defaults[k]||k;f.value=labels[k]||'';f.oninput=()=>labels[k]=f.value;
       const box=el('input',el('label',row,required.has(k)?'Обязательное действие':'Показывать','check'));
       box.type='checkbox';box.checked=!hidden.has(k);box.disabled=required.has(k);
       box.onchange=()=>{box.checked?hidden.delete(k):hidden.add(k);refresh()};
       for(const [delta,text] of [[-1,'↑'],[1,'↓']]){
         if(!keys[i+delta])continue;
         const btn=networkButton(row,text,()=>{
           const a=order.indexOf(k),b=order.indexOf(keys[i+delta]);
           [order[a],order[b]]=[order[b],order[a]];buttons();refresh();
         });
         btn.setAttribute('aria-label',(delta<0?'Выше · ':'Ниже · ')+(defaults[k]||k));
       }
     }
   }
 }
 const media=el('input',el('label',editor,'Свой PNG/GIF — 350×350, до 24 кадров и 256 КБ'));media.type='file';media.accept='image/png,image/gif';const clear=el('input',el('label',editor,p.has_media?'Удалить сохранённое изображение':'Использовать штатную анимацию','check'));clear.type='checkbox';
 const preview=el('section',editor,'','card');el('small',preview,'ПРЕДПРОСМОТР ПАНЕЛИ');const h=el('h3',preview);const copy=el('p',preview);const asset=el('canvas',preview);asset.width=128;asset.height=128;asset.hidden=true;const labelPreview=el('p',preview);function refresh(){h.textContent=title.value||data.panels[key][0];copy.textContent=desc.value||'Живые показатели остаются на карточке';preview.style.borderColor=/^#[0-9a-f]{6}$/i.test(color.value)?color.value:'';labelPreview.replaceChildren();
 const visible=order.filter(k=>!hidden.has(k)&&!inactive.has(k));
 for(const id of (hq?['alarm',...Object.keys(data.groups)]:['all'])){
   const names=visible.filter(k=>section(k)===id).map(k=>labels[k]?.trim()||defaults[k]||k);
   if(!names.length)continue;
   if(data.groups[id])el('strong',labelPreview,'▾ '+(headings[id]?.trim()||data.groups[id][0]));
   el('span',labelPreview,names.join(' · ')).style.display='block';
 }
 }editor.addEventListener('input',refresh);buttons();refresh();
 media.onchange=async()=>{const f=media.files[0];if(!f)return;if(f.size>262144){media.value='';return toast('Файл слишком большой.')}try{const image=await createImageBitmap(f);if(Math.max(image.width,image.height)>350){image.close();media.value='';return toast('Максимальный размер — 350×350.')}asset.hidden=false;const ctx=asset.getContext('2d');ctx.clearRect(0,0,128,128);ctx.drawImage(image,0,0,128,128);image.close()}catch{asset.hidden=true}};
 async function save(op){const value={title:title.value,description:desc.value,color:color.value,motion:mode.value,labels,order,hidden:[...hidden],headings,clear_media:clear.checked};if(op==='save'&&media.files[0]){const bytes=new Uint8Array(await media.files[0].arrayBuffer());if(bytes.length>262144)throw Error('До 256 КБ.');let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));value.media=btoa(binary)}data=await api('panel-style',{gid,key,op,rev:data.rev,value});root.dispatchEvent(new CustomEvent('revision',{bubbles:true,detail:data.rev}));draw();toast(data.channels[key].enabled&&data.channels[key].name?'Оформление сохранено. Панель Discord обновится автоматически.':'Сохранено. Проверьте раздел и канал через /setup.')}
 networkButton(editor,'Сохранить',()=>save('save'));networkButton(editor,'Сбросить',()=>save('reset'));const undo=networkButton(editor,'Предыдущий вариант',()=>save('undo'));undo.disabled=!data.undo.includes(key);
 }choose.onchange=draw;draw();
}
