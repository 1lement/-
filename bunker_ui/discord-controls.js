const discordLabels={
 view_channel:'Просмотр канала',send_messages:'Отправка сообщений',read_message_history:'История сообщений',
 embed_links:'Встроенные ссылки',attach_files:'Вложения',add_reactions:'Реакции',use_application_commands:'Команды приложений',
 connect:'Подключение',speak:'Микрофон',stream:'Трансляции',use_voice_activation:'Голосовая активация',
 change_nickname:'Смена ника',create_instant_invite:'Приглашения',manage_messages:'Управление сообщениями',
 move_members:'Перемещение участников',mute_members:'Отключение микрофона'
}
async function discordPage(form,key,data){
 const call=(op,patch)=>api('discord',{op,gid:data.gid,...patch})
 const wait=el('div',form,'','skeleton')
 const index=await call('index')
 wait.remove()
 if(!form.isConnected)return
 const roles=key==='roleEdit',rights=key==='overwrites'
 const kinds={text:'Текстовый канал',voice:'Голосовой канал',category:'Категория',news:'Канал объявлений'}
 const objects=roles?index.roles.filter(r=>r.edit):index.channels
 const canCreate=!rights&&index.permissions.includes(roles?'manage_roles':'manage_channels')
 const split=el('div',form,'','object-layout')
 const nav=pane(split,roles?'Доступные роли':'Каналы сервера')
 const editor=el('div',split)
 let changed=false,run=0
 function mark(value){
   changed=value;form.dispatchEvent(new Event(value?'draft':'clean'))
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
   el('b',b,obj.name)
   b.title=obj.id
   entries.push([b,obj])
 }
 async function select(obj){
   if(!allowed())return
   mark(false)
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
         for(const [k,v] of Object.entries(response.values)){
           editField(panel,discordLabels[k]||k,String(v),'select',n=>{
             if(n===String(v))delete values[k]
             else values[k]=n==='null'?null:n==='true'
             mark(Object.keys(values).length>0)
           },{items:[['null','Наследовать'],['true','Разрешить'],['false','Запретить']]})
         }
         submit(panel,'overwrite',{channel:obj.id,role:current,values},()=>Object.keys(values).length>0)
       }
       role.onchange=()=>permissions().catch(e=>toast(actionError(e)))
       return await permissions()
     }
     if(roles){
       op='role-save'
       payload={role:obj?.id,name:obj?.name||'',color:obj?.color||'#CD412B',hoist:!!obj?.hoist,permissions:[...(obj?.permissions||[])]}
       bind(box,'name','Название','text',{maxLength:100,required:true})
       bind(box,'color','Цвет','color')
       toggleControl(box,'Отдельная группа участников',payload.hoist,n=>{payload.hoist=n;mark(true)})
       const perms=pane(editor,'Разрешения','Остальные права остаются без изменений.')
       for(const permission of index.basic)toggleControl(perms,discordLabels[permission],payload.permissions.includes(permission),n=>{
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
   const dock=el('div',node,'','savebar')
   el('p',dock,'Изменения применятся в Discord.')
   action(dock,'Применить',async()=>{
     if(!form.reportValidity()||!valid())return
     if(!confirm('Применить изменения в Discord на сервере «'+data.guild+'»?'))return
     form.inert=true
     try{
       await call(op,payload)
       mark(false);toast('Discord подтвердил сохранение')
       const current=await api('state')
       if(form.isConnected&&current.gid===data.gid)dashboard(current)
     }catch(e){toast(actionError(e))}finally{form.inert=false}
   },'primary')
 }
 if(objects.length||canCreate)await select(objects[0]||null)
 else el('p',editor,'Нет доступных объектов. Проверьте разрешения и иерархию ролей.')
}
