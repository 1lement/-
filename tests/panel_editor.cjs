// Run from the project root with jsdom 26 available to Node.
const {JSDOM}=require('jsdom')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const read=name=>fs.readFileSync('bunker_ui/'+name+'.js','utf8')
const w=new JSDOM('<main></main>',{runScripts:'outside-only'}).window
const root=w.document.querySelector('main')
const key='управление'
const labels={alarm:'Антирейд дома',review:'Заявки',lookup:'Поиск',refresh:'Обновить'}
const state={rev:4,settings:{},undo:[],panels:{[key]:['Штаб',Object.keys(labels)]},
 channels:{[key]:{name:'командный',enabled:true}},required:{[key]:['alarm','refresh']},
 defaults:{[key]:labels},groups:{clan:['Клан',['review','lookup']],help:['Помощь',['refresh']]},
 unavailable:[]}
let saved
w.api=async(action,body)=>{
 assert.equal(action,'panel-style')
 if(body.op){saved=body;state.settings[key]=body.value;state.rev++}
 return state
}
w.toast=()=>{}
const fragment=(name,start,end)=>read(name).split(start)[1].split(end)[0]
w.eval('function el('+fragment('app','function el(','function page('))
w.eval('function inputField('+fragment('member','function inputField(','async function servers('))
w.eval(read('network'))
async function run(){
 await w.panelStyleEditor(root,'123')
 const all=selector=>Array.from(root.querySelectorAll(selector))
 const preview=()=>root.querySelector('section').textContent
 assert(preview().includes('Заявки · Поиск'))
 assert(root.textContent.includes('#командный'))
 const visibility=all('.panel-button-option input[type=checkbox]')
 assert(visibility[0].disabled)
 visibility[1].click()
 assert(!preview().includes('Заявки'))
 visibility[1].click()
 await root.querySelector('[aria-label="Ниже · Заявки"]').onclick()
 assert(preview().includes('Поиск · Заявки'))
 const heading=root.querySelector('input[placeholder="Клан"]')
 heading.value='Команда'
 heading.dispatchEvent(new w.Event('input',{bubbles:true}))
 assert(preview().includes('Команда'))
 all('.panel-button-option input[type=checkbox]')[1].click()
 await all('button').find(b=>b.textContent==='Сохранить').onclick()
 assert.equal(saved.value.headings.clan,'Команда')
 assert.equal(saved.value.hidden.join(','),'lookup')
 assert.equal(saved.rev,4)
 assert(!preview().includes('Поиск'))
 console.log('OK · panel editor preview, ordering, visibility, labels and save')
}
run().catch(e=>{console.error(e);process.exitCode=1})
