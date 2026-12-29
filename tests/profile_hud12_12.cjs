// Run from the project root using Node and Python. No npm dependencies.
// A minimal document exercises interaction logic; use a browser for visual approval.
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const {execFileSync}=require('node:child_process')
const fixture=()=>JSON.parse(execFileSync(process.env.PYTHON||'python',['-c',[
 'from core import progress, engine',
 'from tests.test_hud12_12 import USER, NOW, event, cup',
 'import json',
 'db=engine.Store(":memory:")',
 's=db.s',
 's.update(season=engine.season(NOW), cup=cup(), events={"12":event()})',
 'p=db.user(USER)',
 'p.update(xp=5890, contracts=2, sec=4040, bp=250, scrap=300, log=["Старая выплата"])',
 'db.pay(USER, "Начисление", scrap=12)',
 'db.pay(USER, "Списание", scrap=-12)',
 'd=progress.snapshot(s, USER, NOW, member_name=lambda u:"Напарник")',
 'd.update(equip=True, log=True, avatar="")',
 'print(json.dumps(dict(guild="Клан",name="<b>Игрок</b>",roles=["Основа"],player=d,stats=p)))'
].join('\n')],{encoding:'utf8'}))
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.text='';this.classList={add:(...args)=>{this.className+=' '+args.join(' ')}};this.isConnected=true}
 set textContent(x){this.text=String(x??'')}
 get textContent(){return this.text+this.children.map(n=>n.textContent).join('')}
 set innerHTML(x){throw Error('Untrusted HTML')}
 append(n){this.children.push(n)}
 setAttribute(k,v){this.attrs[k]=String(v)}
 removeAttribute(k){delete this.attrs[k]}
 replaceChildren(){this.children=[]}
 *all(){yield this;for(const c of this.children)yield* c.all()}
}
const source=n=>fs.readFileSync('bunker_ui/'+n+'.js','utf8')
function fn(n,start,end){
 const src=source(n)
 return src.slice(src.indexOf('function '+start+'('),src.indexOf('function '+end+'('))
}
async function run(){
 const root=new Element('main')
 let data=fixture(),requests=[],failed=false,accept=true,stale=false
 const ctx={document:{createElement:t=>new Element(t)},toast:()=>{},Desk:{failure:()=>{failed=true}},
   confirm:()=>accept,api:async(path,q)=>{
    requests.push(q);assert.equal(path,'profile')
    if(stale&&q.op){stale=false;throw Object.assign(Error('stale'),{status:409})}
    if(q.op){
      assert.deepEqual(Object.keys(q).sort(),['choice','gid','op','rev','today'])
      assert.equal(q.rev,data.player.rev)
      assert.equal(q.gid,'777')
      data.player.rev++
      if(q.op==='pin')data.player.pins=[q.choice]
      if(q.op==='skin')data.player.skin=Number(q.choice)
    }
    return structuredClone(data)
   }}
 vm.createContext(ctx)
 vm.runInContext([fn('app','el','page'),fn('command','action','preferences5'),fn('member','face','toast'),source('progress')].join('\n'),ctx)
 const draw=()=>ctx.playerProfile12(root,'777',structuredClone(data))
 const nodes=()=>Array.from(root.all())
 const button=text=>{const btn=nodes().find(n=>n.tag==='button'&&n.textContent===text);assert(btn,'Missing '+text);return btn}
 const click=text=>{const b=button(text);assert(!b.disabled);return b.onclick()}
 draw()
 assert(root.textContent.includes('<b>Игрок</b>'))
 assert(root.textContent.includes('Дата приёма в клан неизвестна'))
 await click('Вайп')
 await click('30 дней')
 await click('7 дней')
 accept=false
 await click('Закрыть контракт')
 assert.equal(requests.length,0)
 accept=true
 const job=button('Закрыть контракт')
 await Promise.all([job.onclick(),job.onclick()])
 assert.equal(requests.length,1)
 assert.equal(requests[0].op,'start')
 await click('Награды')
 assert(root.textContent.includes('1000 BP'))
 await click('В витрину')
 assert(root.textContent.includes('Снять с витрины'))
 await click('История')
 assert(root.textContent.includes('Лучший дуэт'))
 assert(root.textContent.includes('Рейд №12'))
 await click('Кошелёк')
 assert(root.textContent.includes('Старая выплата'))
 await click('Расходы скрапа')
 assert(root.textContent.includes('Списание'))
 assert(!root.textContent.includes('Начисление'))
 await click('Оформление')
 await click('Неон')
 await click('Маяк250 скр.')
 assert(root.textContent.includes('Останется 50 скрапа'))
 accept=false
 await click('Купить за 250 скрапа')
 assert.equal(requests.length,2)
 accept=true
 await click('Купить за 250 скрапа')
 assert.equal(requests.at(-1).choice,'35')
 assert(root.textContent.includes('Используется'))
 await click('Медь')
 await click('Шлюз100 скр.')
 stale=true
 await click('Купить за 100 скрапа')
 assert(failed)
 assert.equal(requests.at(-2).op,'skin')
 assert.equal(requests.at(-1).op,undefined)
 assert.equal(requests.length,5)
 data.player.log=false;data.player.equip=false;data.player.themes=[]
 draw()
 await click('Оформление')
 assert(!root.textContent.includes('Фон профиля'))
 assert(!root.textContent.includes('Кошелёк'))
 assert.equal(nodes().filter(n=>n.tag==='button'&&n.textContent==='Витрина').length,0)
 console.log('OK · profile navigation, filters, permissions, stale refresh and purchase confirmation')
}
run().catch(e=>{console.error(e);process.exitCode=1})
