// Run with Node and jsdom 26 from the project directory.
const {JSDOM}=require('jsdom')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const w=new JSDOM('<main><form></form></main>',{runScripts:'outside-only',url:'https://bunker.test/panel'}).window
const root=w.document.querySelector('form')
const read=name=>fs.readFileSync('bunker_ui/'+name+'.js','utf8')
const fragment=(name,start,end)=>read(name).split(start)[1].split(end)[0]
w.eval('function el('+fragment('app','function el(','function page('))
w.eval('function inputField('+fragment('member','function inputField(','async function servers('))
w.eval('function action('+fragment('command','function action(','function preferences5('))
w.symbol=()=>'<svg aria-hidden="true"></svg>'
w.confirm=()=>true
w.toast=()=>{}
w.inviteHref=()=>true
w.activeGuild='123456789012345678'
w.Desk={
 valid:()=>true,draft:()=>{},run:(_btn,fn)=>fn(),message:e=>e.message,
 preview:(host,title)=>{const card=w.el('section',host,'','live-card');w.el('small',card,title);return w.el('div',card,'','live-content')}
}
w.eval(read('settings'));w.eval(read('hub'));w.eval(read('network'))
const button=text=>Array.from(root.querySelectorAll('button')).find(b=>b.textContent===text)
const settle=()=>new Promise(resolve=>setImmediate(resolve))

async function run(){
 const bindings={'Лидер':{primary:'1',extra:[]},'Основа':{primary:'2',extra:[]},'Рекрут':{primary:'3',extra:[]}}
 const data={access_warnings:['Канал · права изменены вручную','Канал · права изменены вручную'],
  pools:{roles:[['1','Leader'],['2','Main'],['3','Trial'],['4','Extra']],recognition:[['1','Leader'],['2','Main'],['3','Trial'],['4','Extra'],['5','Recognition only']]}}
 w.settingsPage(root,'roles',data,{bindings},()=>{},()=>{})
 const changes=root.querySelector('.compact-changes')
 assert.equal(changes.open,false)
 assert.equal(changes.querySelectorAll('p').length,1)
 const roles=Array.from(root.querySelectorAll('.binding-nav-item b')).map(o=>o.textContent)
 assert(roles.includes('Основа / Мейн стак')&&roles.includes('Рекрут'))
 assert(!roles.includes('Мейн стак')&&!roles.includes('Основа'))
 const extra=()=>[...root.querySelectorAll('.binding-object')].find(o=>o.querySelector('b').textContent==='Extra')
 const byTitle=(host,title)=>[...host.querySelectorAll('button')].find(b=>b.textContent===title)
 byTitle(extra(),'Привязать').click()
 assert.equal(bindings['Лидер'].primary,'1');assert(bindings['Лидер'].extra.includes('4'))
 byTitle(extra(),'Сделать основной').click()
 assert.equal(bindings['Лидер'].primary,'4');assert(bindings['Лидер'].extra.includes('1'))
 byTitle(extra(),'Только распознавание').click()
 assert.equal(bindings['Лидер'].primary,'');assert(bindings['Лидер'].extra.includes('4'))
 assert(![...root.querySelectorAll('.binding-object')].some(o=>o.querySelector('b').textContent==='Main'))
 root.replaceChildren()
 const channels={'сборы':'100','вайпы':'101'}
 w.settingsPage(root,'channels',{choices:{channels:{'сборы':'text','вайпы':'text'}},
  pools:{text:[['100','Сборы'],['101','Вайпы'],['102','Новый канал']]}},{channels},()=>{},()=>{})
 assert.equal(root.querySelectorAll('.binding-nav-item').length,2)
 byTitle(root,'Заменить').click()
 assert.equal(channels['сборы'],'102')
 root.replaceChildren()
 let profile={gid:w.activeGuild,name:'Test Clan',tag:'TC',is_public:false,recruiting:1,edit_revision:'old'}
 const saves=[]
 w.api=async(action,body={})=>{
  if(action==='state')return {gid:w.activeGuild}
  assert.equal(action,'clan-profile')
  if(body.op==='get')return {...profile}
  saves.push(body);profile={...profile,...body,edit_revision:String(saves.length)}
  return {is_public:profile.is_public,edit_revision:profile.edit_revision,rev:saves.length}
 }
 await w.clanProfileEditor(root)
 assert(root.textContent.includes('Черновик · не опубликовано'))
 root.onsubmit(new w.Event('submit',{cancelable:true}));await settle()
 assert.equal(saves[0].is_public,true)
 assert(root.textContent.includes('Карточка опубликована и доступна в топе.'))
 await button('Скрыть из каталога').onclick()
 assert.equal(saves[1].is_public,false)
 assert(root.textContent.includes('Карточка скрыта из топа.'))
 root.replaceChildren()
 const wipe=Math.floor(Date.now()/1000)+3600
 const state={wipe,revision:7,history:[],plan:{server:'Test Rust',description:'Go'},counts:{yes:2,maybe:0,no:1},
  roles:{},professions:['Универсал'],roster:[],assignees:[],servers:[],publication:{channel:'123456789012345679',name:'вайпы',ready:true,last:null}}
 let sent=[]
 w.api=async(action,body={})=>{
  assert.equal(action,'wipe-ready')
  if(body.op==='publish'){
   sent.push(body)
   state.publication.last={message:'456',revision:7,published:Math.floor(Date.now()/1000)}
   return {ok:true,tracked:true}
  }
  return state
 }
 await w.wipeCenter(root,w.activeGuild,()=>{})
 assert.equal(sent.length,0)
 assert(root.textContent.includes('Публикация в Discord'))
 const note=root.querySelector('.wipe-publish textarea');note.value='Готовимся'
 note.dispatchEvent(new w.Event('input',{bubbles:true}))
 assert(root.querySelector('.wipe-preview').textContent.includes('Готовимся'))
 await button('Опубликовать через вебхук').onclick()
 assert.equal(sent.length,1);assert.equal(sent[0].revision,7);assert.equal(sent[0].confirm,true)
 assert.equal(sent[0].channel,'123456789012345679')
 assert(button('Обновить сообщение через вебхук'))
 w.close()
 console.log('OK · folded role warnings, canonical display names, publish/hide clan, explicit wipe preview and publish')
}
run().catch(e=>{w.close();console.error(e);process.exitCode=1})
