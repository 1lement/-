/* Only versioned public static assets; never cache HTML, API, OAuth or user data. */
const CACHE='bunker-static-center08-20261226';
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const key of await caches.keys())if(key.startsWith('bunker-static-')&&key!==CACHE)await caches.delete(key);await self.clients.claim()})()));
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url);
 if(e.request.method!=='GET'||u.origin!==self.location.origin||!u.pathname.startsWith('/ui/')||u.searchParams.get('v')!=='center08-20261226'||! /\.(css|js|woff2|png|svg|webp|gif|webmanifest)$/.test(u.pathname))return;
 e.respondWith((async()=>{const cache=await caches.open(CACHE);const cached=await cache.match(e.request);if(cached)return cached;const r=await fetch(e.request);if(r.ok&&r.type==='basic')await cache.put(e.request,r.clone());return r})());
});
