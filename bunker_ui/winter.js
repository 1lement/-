/* Local seasonal preferences. Decorations never receive pointer events. */
;(()=>{
 const button=document.querySelector('.weather'), key='bunker.winter.1'
 const levels=['Без снега','Лёгкий снег','Снегопад','Метель']
 const defaults={winter:true,lights:true,level:2}
 try{if(sessionStorage.getItem('bunker.season')==='off')defaults.winter=false}catch{}
 const settings={...defaults}
 let personal=false
 try{const p=JSON.parse(localStorage.getItem(key))
   personal=typeof p?.winter==='boolean'
   for(const name of ['winter','lights'])if(typeof p?.[name]==='boolean')settings[name]=p[name]
   if(Number.isInteger(p?.level)&&levels[p.level])settings.level=p.level
 }catch{}
 const lights=el('div',document.querySelector('.site-header'),'','garland')
 lights.setAttribute('aria-hidden','true')
 const snow=el('canvas',document.body,'','snowfall')
 snow.setAttribute('aria-hidden','true')
 const reduce=matchMedia('(prefers-reduced-motion: reduce)')
 let w=0,h=0,flakes=[],frame=0,last=0,clock=0,ctx
 // Rasterize each real glyph independently, following its upper silhouette.
 // The canvas is decorative only: no text is replaced and letter gaps stay open.
 const snowTitles='#home-title,.page-title,.site-nav .brand,.workbench .layout>article>h3'
 const titleCache=new WeakMap()
 let titleFrame=0
 function titleSnow(){
   if(titleFrame)return
   titleFrame=requestAnimationFrame(()=>{
     titleFrame=0
     if(!settings.winter)return
     for(const title of document.querySelectorAll(snowTitles))paintTitle(title)
   })
 }
 function paintTitle(title){
   const style=getComputedStyle(title),size=parseFloat(style.fontSize),rect=title.getBoundingClientRect()
   if(size<12||rect.width<5||rect.height<5||style.display==='none')return
   const textNodes=[...title.childNodes].filter(n=>n.nodeType===Node.TEXT_NODE)
   const signature=[textNodes.map(n=>n.data).join(''),style.fontFamily,style.fontSize,style.fontWeight,style.letterSpacing,rect.width,rect.height].join('|')
   if(titleCache.get(title)===signature&&title.querySelector('.glyph-snow'))return
   const pad=Math.ceil(size*.22)+5,scale=2
   let overlay=title.querySelector('.glyph-snow')
   if(!overlay){overlay=el('canvas',title,'','glyph-snow');overlay.setAttribute('aria-hidden','true')}
   overlay.width=Math.ceil((rect.width+pad*2)*scale);overlay.height=Math.ceil((rect.height+pad*2)*scale)
   Object.assign(overlay.style,{width:overlay.width/scale+'px',height:overlay.height/scale+'px',left:-pad+'px',top:-pad+'px'})
   const out=overlay.getContext('2d');if(!out)return
   const mask=document.createElement('canvas'),m=mask.getContext('2d',{willReadFrequently:true});if(!m)return
   const font=style.fontStyle+' '+style.fontWeight+' '+size*scale+'px '+style.fontFamily
   const depth=Math.max(2.2,Math.min(22,size*.083*scale))
   const range=document.createRange()
   let letterIndex=0
   const noise=(x,i)=>.53+.25*Math.sin(x*.12+i*2.71)+.14*Math.sin(x*.36+i*1.71)+.06*Math.sin(x*.91+i*3.1)
   for(const node of textNodes){
     for(let offset=0;offset<node.length;){
       const glyph=String.fromCodePoint(node.data.codePointAt(offset)),start=offset;offset+=glyph.length
       if(!glyph.trim())continue
       range.setStart(node,start);range.setEnd(node,offset)
       const r=range.getBoundingClientRect();if(!r.width||!r.height)continue
       const char=style.textTransform==='uppercase'?glyph.toUpperCase():style.textTransform==='lowercase'?glyph.toLowerCase():glyph
       const margin=Math.ceil(size*.12*scale)
       m.font=font;const metrics=m.measureText(char)
       mask.width=Math.ceil(Math.max(r.width*scale,metrics.width)+margin*2)
       mask.height=Math.ceil(Math.max(r.height*scale, size*scale*1.35)+margin*2)
       m.font=font;m.fillStyle='#fff'
       const baseline=margin+(metrics.fontBoundingBoxAscent||size*scale*.85)
       m.fillText(char,margin,baseline)
       const pixels=m.getImageData(0,0,mask.width,mask.height).data
       const tops=new Int32Array(mask.width).fill(-1)
       let highest=mask.height
       for(let x=0;x<mask.width;x++)for(let y=0;y<mask.height;y++){
         if(pixels[(y*mask.width+x)*4+3]>160){tops[x]=y;highest=Math.min(highest,y);break}
       }
       const ox=Math.round((r.left-rect.left+pad)*scale)-margin,oy=Math.round((r.top-rect.top+pad)*scale)-margin
       const maxDrop=size*scale*.19
       const valid=x=>tops[x]>=0&&tops[x]-highest<=maxDrop
       for(let i=0;i<tops.length;){
         if(!valid(i)){i++;continue}
         const first=i++
         while(i<tops.length&&valid(i)&&Math.abs(tops[i]-tops[i-1])<=depth*1.35)i++
         const end=i
         if(end-first<Math.max(3,scale*1.5))continue
         const rise=x=>{
           const edge=Math.min(1,(x-first+1)/(depth*1.15),(end-x)/(depth*1.15))
           return depth*(.4+.68*noise(x,letterIndex))*edge
         }
         out.beginPath()
         out.moveTo(ox+first,oy+tops[first]+1)
         for(let x=first;x<end;x++)out.lineTo(ox+x,oy+tops[x]-rise(x))
         for(let x=end-1;x>=first;x--)out.lineTo(ox+x,oy+tops[x]+Math.min(depth*.42,rise(x)*.68))
         out.closePath()
         const g=out.createLinearGradient(0,oy+highest-depth,0,oy+highest+depth*1.6)
         g.addColorStop(0,'#ffffff');g.addColorStop(.58,'#f3faff');g.addColorStop(1,'#a6c4d6')
         out.fillStyle=g;out.shadowColor='#182b3e90';out.shadowBlur=depth*.43;out.shadowOffsetY=depth*.26;out.fill()
         out.shadowColor='transparent';out.shadowBlur=0;out.shadowOffsetY=0
         for(let x=first+2;x<end-2;x+=Math.max(2,Math.round(depth*.32))){
           if(rise(x)<1.5)continue
           out.fillStyle='rgba(255,255,255,.55)';out.beginPath()
           out.arc(ox+x,oy+tops[x]-rise(x)*.72,Math.max(.5,depth*.13)*noise(x+7,letterIndex),0,Math.PI*2);out.fill()
         }
       }
       letterIndex++
     }
   }
   titleCache.set(title,signature)
 }
 document.fonts?.ready.then(()=>{for(const t of document.querySelectorAll(snowTitles))titleCache.delete(t);titleSnow()})
 new MutationObserver(changes=>{
   if(changes.some(c=>!c.target.closest?.('.glyph-snow')&&[...c.addedNodes,...c.removedNodes].some(n=>
       n.nodeType===Node.TEXT_NODE&&c.target.matches?.(snowTitles)||n.nodeType===Node.ELEMENT_NODE&&!n.matches('.glyph-snow')&&(n.matches(snowTitles)||n.querySelector(snowTitles)))))titleSnow()
 }).observe(document.body,{childList:true,subtree:true})
 function resize(){
   w=innerWidth;h=innerHeight
   const bays=Math.max(2,Math.round(w/340))
   lights.replaceChildren()
   for(let j=0;j<bays;j++){
     const bay=el('div',lights)
     for(let i=0;i<8;i++){
       const bulb=el('i',bay),x=(i+.5)/8
       bulb.style.left=(x*100)+'%';bulb.style.top=(4*x*(1-x)*12)+'px'
       bulb.style.setProperty('--slope',((.5-x)*46+(i%2?7:-7))+'deg')
       bulb.style.animationDelay=(-(i*1.7+j*.4))+'s'
     }
   }
   reset()
   titleSnow()
 }
 function reset(){
   cancelAnimationFrame(frame);frame=0;last=0
   snow.hidden=!settings.winter||!settings.level
   if(snow.hidden){snow.width=1;snow.height=1;flakes=[];return}
   const dpr=Math.min(devicePixelRatio||1,1.5,Math.sqrt(3000000/(w*h)))
   snow.width=w*dpr;snow.height=h*dpr
   ctx=snow.getContext('2d')
   if(!ctx)return
   ctx.scale(dpr,dpr)
   const area=w*h/1000000, count=Math.round(Math.min(155,Math.max(32,area*86))*[0,.55,1.3,2.4][settings.level])
   flakes=Array.from({length:count},()=>{
     const z=Math.random()**2
     return {x:Math.random()*w,y:Math.random()*h,r:.62+z*2.35,v:16+z*54,a:.25+Math.random()*.55,phase:Math.random()*6.28}
   })
   sync()
 }
 function paint(now){
   frame=0
   if(document.hidden||snow.hidden||!ctx)return
   const still=reduce.matches||document.body.classList.contains('still57')
   if(!still)frame=requestAnimationFrame(paint)
   if(last&&now-last<32&&!still)return
   const dt=still||!last?0:Math.min(.068,(now-last)/1000)
   last=now;clock+=dt
   ctx.clearRect(0,0,w,h)
   ctx.fillStyle='#f0f9ff'
   for(const f of flakes){
     f.y+=f.v*dt*(settings.level===3?1.6:1)
     f.x+=dt*(Math.sin(clock*.85+f.phase)*12+f.v*(.22*Math.sin(clock*.48)+(settings.level===3?.62:.08)))
     if(f.y>h+5){f.y=-4;f.x=Math.random()*w}
     if(f.x>w+5)f.x=-4
     if(f.x< -5)f.x=w+4
     ctx.globalAlpha=f.a*(.87+.13*Math.cos(f.phase+clock*1.8))
     ctx.beginPath();ctx.arc(f.x,f.y,f.r,0,Math.PI*2);ctx.fill()
     if(f.r>2){ctx.globalAlpha*=.15;ctx.beginPath();ctx.arc(f.x,f.y,f.r*1.8,0,Math.PI*2);ctx.fill()}
   }
 }
 function sync(){
   cancelAnimationFrame(frame);last=0
   if(!snow.hidden&&ctx)paint(performance.now())
 }
 function apply(repaint=true){
   document.body.classList.toggle('winter',settings.winter)
   lights.hidden=!settings.winter||!settings.lights
   button.setAttribute('aria-pressed',String(settings.winter))
   if(repaint)reset()
   titleSnow()
 }
 let published=false
 function siteSeason(winter){
   defaults.winter=winter
   try{sessionStorage.setItem('bunker.season',winter?'on':'off')}catch{}
   if(!personal&&settings.winter!==winter){settings.winter=winter;apply()}
 }
 siteContent.then(data=>{if(!published&&typeof data?.winter==='boolean')siteSeason(data.winter)})
 document.addEventListener('bunker-season',e=>{published=true;siteSeason(e.detail)})
 function save(){personal=true;try{localStorage.setItem(key,JSON.stringify(settings))}catch{}apply()}
 button.onclick=()=>{
   const {box}=Desk.dialog('Зимнее оформление','season')
   el('p',box,'Настройки действуют на этом устройстве.')
   const theme=toggleControl(box,'Зимняя тема',settings.winter,v=>{settings.winter=v;refresh();save()})
   const lamp=toggleControl(box,'Гирлянда',settings.lights,v=>{settings.lights=v;save()})
   const choices=el('div',box,'','weather-levels')
   const buttons=levels.map((n,i)=>action(choices,n,()=>{settings.level=i;settings.winter=theme.checked=true;refresh();save()}))
   const note=el('small',box)
   function refresh(){
     lamp.disabled=!settings.winter
     buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String((settings.winter?settings.level:0)===i)))
     note.textContent=reduce.matches||document.body.classList.contains('still57')?'Анимация отключена. Снежинки останутся неподвижными.':'В фоновой вкладке снегопад приостанавливается.'
   }
   action(box,'Обычное оформление',()=>{settings.winter=theme.checked=false;refresh();save()})
   action(box,'Как на сайте',()=>{
     personal=false;try{localStorage.removeItem(key)}catch{}
     Object.assign(settings,defaults);theme.checked=settings.winter;lamp.checked=settings.lights
     refresh();apply()
   })
   refresh()
 }
 let delay
 addEventListener('resize',()=>{clearTimeout(delay);delay=setTimeout(resize,160)})
 document.addEventListener('visibilitychange',sync)
 document.addEventListener('bunker-quality',sync)
 new MutationObserver(sync).observe(document.body,{attributes:true,attributeFilter:['class']})
 apply(false);resize()
})()
