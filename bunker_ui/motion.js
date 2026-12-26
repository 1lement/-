// Motion is optional; the page stays complete with animations disabled.
;(()=>{
 const quiet=matchMedia('(prefers-reduced-motion: reduce)')
 const paused=()=>quiet.matches||document.body.classList.contains('still57')||document.hidden
 const hero=document.querySelector('.citadel-hero')
 const reveal=new IntersectionObserver(rows=>{
   for(const row of rows)if(row.isIntersecting){
     row.target.classList.add('visible-now');reveal.unobserve(row.target)
   }
 },{rootMargin:'0px 0px 45px'})
 if(hero&&route==='/'){
   for(const node of document.querySelectorAll('.feature-card,.showcase-copy,.showcase-art,.immersive-scene .scene-copy,.world-visual,.tier-card,.home-news,.faq5,.home-clan-cta')){
     node.classList.add('approach');reveal.observe(node)
   }
   const layer=el('div',hero,'','ambience')
   layer.setAttribute('aria-hidden','true')
   const sky=el('div',layer,'','sky')
   el('div',layer,'','smoke')
   const canvas=el('canvas',layer)
   const ctx=canvas.getContext('2d')
   const sparks=Array.from({length:64},()=>[Math.random(),Math.random(),Math.random()*1.7+.35,Math.random()*8])
   let frame=0,last=0,clock=0,x=0,y=0,dx=0,dy=0,visible=false
   const resize=()=>{canvas.width=hero.clientWidth;canvas.height=hero.clientHeight}
   new ResizeObserver(resize).observe(hero);resize()
   function paint(now){
     frame=0
     if(paused()||!visible||!hero.isConnected)return
     frame=requestAnimationFrame(paint)
     if(now-last<30)return
     clock+=Math.min(50,now-last)/1000;last=now
     x+=(dx-x)*.075;y+=(dy-y)*.075
     sky.style.transform='translate3d('+x+'px,'+(y+Math.min(13,scrollY*.035))+'px,0) scale('+(1.072+.019*Math.sin(clock*.34))+')'
     if(!ctx||document.body.dataset.immQuality==='balanced')return
     const w=canvas.width,h=canvas.height
     ctx.clearRect(0,0,w,h)
     ctx.shadowColor='#ff5a14';ctx.shadowBlur=6
     for(const [a,b,size,c] of sparks){
       const age=(b+clock*(.029+size*.026))%1
       const px=w*a+Math.sin(age*7+c)*20+age*90+x*size
       const py=h*(1-age*.93)+y*size
       ctx.fillStyle='rgba(255,154,70,'+(Math.sin(age*Math.PI)*(.48+.3*Math.sin(c+age*29)))+')'
       ctx.fillRect(px,py,size,size*1.35)
     }
   }
   function sync(){
     cancelAnimationFrame(frame);frame=0
     layer.hidden=paused()
     if(!paused()&&visible)frame=requestAnimationFrame(paint)
   }
   hero.addEventListener('pointermove',e=>{
     if(e.pointerType!=='mouse')return
     const rect=hero.getBoundingClientRect()
     dx=(.5-(e.clientX-rect.left)/rect.width)*22;dy=(.5-(e.clientY-rect.top)/rect.height)*14
   })
   hero.onpointerleave=()=>{dx=dy=0}
   new IntersectionObserver(rows=>{visible=rows[0].isIntersecting;sync()}).observe(hero)
   quiet.addEventListener('change',sync);document.addEventListener('visibilitychange',sync)
   document.addEventListener('bunker-quality',()=>{toggle();sync()})
   const pause=action(hero,'',()=>{
     const off=!document.body.classList.contains('still57')
     document.body.classList.toggle('still57',off)
     try{localStorage.still57=String(off)}catch{}
     toggle();sync()
   },'motion-toggle')
   function toggle(){
     const off=document.body.classList.contains('still57')
     pause.textContent=off?'▶':'Ⅱ'
     pause.title=off?'Включить движение':'Остановить движение'
     pause.setAttribute('aria-label',pause.title)
   }
   toggle();sync()
 }
})()
