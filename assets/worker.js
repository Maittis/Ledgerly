// Only the offline help screen is cached. Never cache signed-in API responses.
self.addEventListener('install',e=>e.waitUntil(caches.open('ledgerly-public-1').then(c=>c.addAll(['/assets/offline.html','/assets/theme.js'])).then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()))
self.addEventListener('fetch',e=>{
 if(e.request.url===location.origin+'/assets/theme.js')e.respondWith(fetch(e.request).catch(()=>caches.match('/assets/theme.js')))
 if(e.request.mode==='navigate'&&new URL(e.request.url).pathname==='/')
 e.respondWith(fetch(e.request).catch(()=>caches.match('/assets/offline.html')))
})
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(self.clients.openWindow('/'))})
