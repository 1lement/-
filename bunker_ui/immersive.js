/* Controls are local to the device; no private data is stored in the service worker. */
;(()=>{
 const allowed=['performance','balanced','immersive']
 let quality='balanced'
 try{const saved=localStorage.getItem('bunker-quality');if(allowed.includes(saved))quality=saved}catch{}
 const reduce=matchMedia('(prefers-reduced-motion: reduce)')
 function apply(){document.body.dataset.immQuality=quality;document.body.classList.toggle('still57',quality==='performance'||reduce.matches)}
 apply();document.dispatchEvent(new Event('bunker-quality'));reduce.addEventListener('change',apply)
 const settings=document.createElement('div');settings.className='imm-settings'
 const picker=document.createElement('select');picker.setAttribute('aria-label','Качество графики')
 for(const [k,n] of [['performance','Performance'],['balanced','Balanced'],['immersive','Immersive']])picker.add(new Option(n,k))
 picker.value=quality;picker.onchange=()=>{quality=picker.value;try{localStorage.setItem('bunker-quality',quality)}catch{}apply();document.dispatchEvent(new Event('bunker-quality'))}
 settings.append(picker);document.querySelector('.site-footer')?.prepend(settings)
 const nav=document.createElement('nav');nav.className='imm-mobile-nav';nav.setAttribute('aria-label','Быстрая навигация');for(const [path,label] of [['/','Главная'],['/clan-top','Кланы'],['/panel','Штаб'],['/servers#profile','Профиль']]){const link=document.createElement('a');link.href=path;link.textContent=label;if(location.pathname===path.split('#')[0])link.setAttribute('aria-current','page');nav.append(link)}document.body.append(nav)
 let installEvent;const install=document.createElement('button');install.type='button';install.hidden=true;install.textContent='Установить BUNKER';settings.append(install);addEventListener('beforeinstallprompt',e=>{e.preventDefault();installEvent=e;install.hidden=false});install.onclick=async()=>{if(!installEvent)return;await installEvent.prompt();installEvent=null;install.hidden=true};addEventListener('appinstalled',()=>{install.hidden=true;installEvent=null})
 const progress=document.createElement('div');progress.className='imm-progress';progress.setAttribute('aria-hidden','true');document.body.append(progress)
 let pending=false
 const scroll=()=>{if(pending)return;pending=true;requestAnimationFrame(()=>{pending=false;if(route==='/'&&scrollY<innerHeight*1.6&&!reduce.matches&&!document.body.classList.contains('still57'))document.body.style.setProperty('--depth',Math.min(scrollY*.11,85)+'px');const max=document.documentElement.scrollHeight-innerHeight;progress.style.transform='scaleX('+(max>0?Math.min(1,scrollY/max):0)+')'})}
 addEventListener('scroll',scroll,{passive:true});addEventListener('resize',scroll);scroll()
 let tiltFrame=0,tiltTarget=null,tiltEvent=null
 document.addEventListener('pointermove',e=>{
   if(document.body.classList.contains('still57')||quality==='performance'||reduce.matches||e.pointerType!=='mouse')return
   const card=e.target.closest('.feature-card,.clan-card,.module-card,.tier-card,.screen5,.live-card,.widget:not(.metrics5),.card,.guild,.module-grid06 label,.shortcuts06 a,.server-cards a,.setting-box,.recruit-preview');if(!card)return
   tiltTarget=card;tiltEvent=e;if(tiltFrame)return
   tiltFrame=requestAnimationFrame(()=>{tiltFrame=0;const card=tiltTarget,e=tiltEvent;if(!card?.isConnected||!e)return;const r=card.getBoundingClientRect();if(!r.width||!r.height)return;card.classList.add('imm-tilt');card.style.setProperty('--beam-x',(e.clientX-r.left)+'px');card.style.setProperty('--beam-y',(e.clientY-r.top)+'px');card.style.setProperty('--imm-x',((.5-(e.clientY-r.top)/r.height)*3)+'deg');card.style.setProperty('--imm-y',(((e.clientX-r.left)/r.width-.5)*4)+'deg')})
 })
 document.addEventListener('pointerout',e=>{const card=e.target.closest?.('.imm-tilt');if(card&&!card.contains(e.relatedTarget)){if(tiltTarget===card){cancelAnimationFrame(tiltFrame);tiltFrame=0;tiltTarget=null}card.style.removeProperty('--imm-x');card.style.removeProperty('--imm-y');card.classList.remove('imm-tilt')}})
 if('serviceWorker' in navigator&&location.protocol==='https:')navigator.serviceWorker.register('/sw.js',{scope:'/'}).catch(()=>{})
})()
