const discordLabels={
 view_channel:'Просмотр канала',send_messages:'Отправка сообщений',read_message_history:'История сообщений',
 embed_links:'Встроенные ссылки',attach_files:'Вложения',add_reactions:'Реакции',use_application_commands:'Команды приложений',
 connect:'Подключение',speak:'Микрофон',stream:'Трансляции',use_voice_activation:'Голосовая активация',
 change_nickname:'Смена ника',create_instant_invite:'Приглашения',manage_messages:'Управление сообщениями',
 move_members:'Перемещение участников',mute_members:'Отключение микрофона'
}
async function discordPage(form,key,data){
 const call=(op,patch)=>api('discord',{op,gid:data.gid,...patch})
 const index=await call('index')
 if(!form.isConnected)return
 const roles=key==='roleEdit',rights=key==='overwrites'
 const kinds={text:'Текстовый канал',voice:'Голосовой канал',category:'Категория',news:'Канал объявлений'}
 const objects=roles?index.roles.filter(r=>r.edit):index.channels
 const canCreate=!rights&&index.permissions.includes(roles?'manage_roles':'manage_channels')
 const split=el('div',form,'','object-layout')
 const nav=pane(split,roles?'Доступные роли':'Каналы сервера')
 const editor=el('div',split)
 let changed=false,run=0,selectedObject
 function mark(value){
   changed=value;const dock=editor.querySelector('.object-dock');if(dock)dock.hidden=!value;form.dispatchEvent(new Event(value?'draft':'clean'))
 }
 function allowed(){return !changed||confirm('Сбросить изменения объекта Discord?')}
 const entries=[]
 findBox(nav,'Название или ID',q=>{
   for(const [btn,o] of entries)btn.hidden=!(o.name+' '+o.id).toLowerCase().includes(q)
 })
 const menu=el('div',nav,'','object-list')
 if(canCreate)action(nav,roles?'＋ Создать роль':'＋ Создать канал',()=>select(null),'primary')
 for(const obj of objects){
   const b=action(menu,'',()=>select(obj),'object-button')
   b.innerHTML=symbol(roles?'Shield':({voice:'Headphones',category:'Folder'})[obj.type]||'Hash')
   if(roles&&obj.color!=='#000000')b.firstChild.style.color=obj.color
   const labels=el('span',b,'','binding-nav-label')
   el('b',labels,obj.name);el('small',labels,obj.id)
   b.title=obj.id
   entries.push([b,obj])
 }
 async function select(obj){
   if(!allowed())return
   mark(false)
   selectedObject=obj
   const stamp=++run
   for(const [b,o] of entries)b.setAttribute('aria-pressed',String(o===obj))
   editor.replaceChildren()
   const box=pane(editor,obj?.name||(roles?'Новая роль':'Новый канал'),obj?.id)
   function bind(node,field,title,kind='text',opts={}){
     return editField(node,title,payload[field],kind,v=>{payload[field]=v;mark(true)},opts)
   }
   let payload={},op
   try{
     if(rights){
       if(!obj)return
       const available=index.roles.filter(r=>r.overwrite)
       if(!available.length)return el('p',box,'Нет доступных ролей. Проверьте права бота и иерархию.')
       findBox(box,'Найти роль для настройки доступа',q=>{
         const chosen=role.value
         role.replaceChildren()
         for(const r of available.filter(r=>r.id===chosen||(r.name+' '+r.id).toLowerCase().includes(q)))role.add(new Option(r.name,r.id))
         role.value=chosen
       })
       const role=editField(box,'Роль',available[0].id,'select',()=>{},{items:available.map(r=>[r.id,r.name])})
       const panel=el('div',box)
       let current=role.value,choice=0
       async function permissions(){
         if(!allowed()){role.value=current;return}
         current=role.value;mark(false);panel.replaceChildren()
         const seq=++choice
         const response=await call('channel',{channel:obj.id,role:current})
         if(stamp!==run||seq!==choice||!panel.isConnected)return
         const values={}
         const table=el('div',panel,'','permission-table')
         for(const [k,v] of Object.entries(response.values)){
           const row=el('div',table,'','permission-row')
           el('b',row,discordLabels[k]||k)
           const options=el('div',row,'','permission-segments')
           let chosen=String(v)
           const buttons=[]
           for(const [n,label] of [['null','Наследовать'],['true','Разрешить'],['false','Запретить']]){
             const btn=action(options,label,()=>{
               chosen=n
               if(n===String(v))delete values[k]
               else values[k]=n==='null'?null:n==='true'
               for(const [b,key] of buttons)b.setAttribute('aria-pressed',String(key===chosen))
               row.classList.toggle('edited',Object.hasOwn(values,k))
               mark(Object.keys(values).length>0)
             },'permission-'+n)
             buttons.push([btn,n]);btn.setAttribute('aria-pressed',String(n===chosen))
           }
         }
         submit(panel,'overwrite',{channel:obj.id,role:current,values},()=>Object.keys(values).length>0)
       }
       role.onchange=()=>permissions().catch(e=>toast(actionError(e)))
       return await permissions()
     }
     if(roles){
       op='role-save'
       payload={role:obj?.id,name:obj?.name||'',color:obj?.color||'#CD412B',hoist:!!obj?.hoist,permissions:[...(obj?.permissions||[])]}
       const rolePreview=el('div',box,'','discord-role-preview')
       rolePreview.insertAdjacentHTML('afterbegin',symbol('Shield'));const previewText=el('strong',rolePreview)
       bind(box,'name','Название','text',{maxLength:100,required:true})
       bind(box,'color','Цвет','color')
       const refreshRole=()=>{previewText.textContent=payload.name||'Новая роль';rolePreview.style.color=payload.color==='#000000'?'#dce4ef':payload.color}
       box.addEventListener('input',refreshRole);refreshRole()
       toggleControl(box,'Отдельная группа участников',payload.hoist,n=>{payload.hoist=n;mark(true)})
       const perms=pane(editor,'Разрешения','Остальные права остаются без изменений.')
       const grid=el('div',perms,'','setting-grid')
       for(const permission of index.basic)toggleControl(grid,discordLabels[permission]||permission,payload.permissions.includes(permission),n=>{
         payload.permissions=n?[...payload.permissions,permission]:payload.permissions.filter(k=>k!==permission);mark(true)
       })
     }else{
       op=obj?'channel-edit':'channel-create'
       const detail=obj?await call('channel',{channel:obj.id}):{}
       if(run!==stamp||!form.isConnected)return
       payload={type:obj?.type||'text',channel:obj?.id,name:'',topic:'',slow:0,limit:0,parent:'',...detail}
       bind(box,'name','Название','text',{maxLength:100,required:true})
       const type=obj?null:bind(box,'type','Тип','select',{items:Object.entries(kinds).slice(0,3)})
       const extra=el('div',box)
       function fields(){
         extra.replaceChildren()
         if(!obj&&payload.type!=='category')bind(extra,'parent','Категория','select',{items:[['','Без категории'],...index.channels.filter(c=>c.type==='category').map(c=>[c.id,c.name])]})
         if(['text','news'].includes(payload.type)){
           bind(extra,'topic','Описание','area',{maxLength:1024})
           bind(extra,'slow','Медленный режим, секунд','number',{min:0,max:21600,required:true})
         }
         if(payload.type==='voice')bind(extra,'limit','Мест · 0 без лимита','number',{required:true,min:0,max:99})
       }
       if(type)type.onchange=fields
       fields()
     }
     submit(editor,op,payload)
   }catch(e){if(stamp===run)el('p',box,actionError(e),'warn')}
 }
 function submit(node,op,payload,valid=()=>true){
   const dock=el('div',node,'','savebar dock object-dock')
   dock.hidden=!changed
   el('div',dock,'Есть несохранённые изменения')
   action(dock,'Сбросить',()=>{mark(false);select(selectedObject)})
   const commit=action(dock,'Сохранить',()=>Desk.run(commit,async()=>{
     if(!form.reportValidity()||!valid())return
     if(!confirm('Применить изменения в Discord на сервере «'+data.guild+'»?'))return
     form.inert=true
     try{
       await call(op,payload)
       mark(false);toast('Discord подтвердил сохранение')
       const current=await api('state')
       if(form.isConnected&&current.gid===data.gid)dashboard(current)
     }finally{form.inert=false}
   }),'primary')
 }
 if(objects.length||canCreate)await select(objects[0]||null)
 else Desk.empty(editor,'Нет доступных объектов','Проверьте разрешения и иерархию ролей.','Диагностика',()=>location.assign('/panel?section=diagnostics'),'Lock')
}
