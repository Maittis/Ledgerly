// Only the offline help screen is cached. Never cache signed-in API responses.
self.addEventListener('install',e=>e.waitUntil(caches.open('ledgerly-public-1').then(c=>c.add('/assets/offline.html')).then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()))
self.addEventListener('fetch',e=>{
 if(e.request.mode==='navigate'&&new URL(e.request.url).pathname==='/')
 e.respondWith(fetch(e.request).catch(()=>caches.match('/assets/offline.html')))
})
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(self.clients.openWindow('/'))})
