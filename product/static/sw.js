// Only public shell files enter the browser cache. Always fetch private data online.
const cacheId = 'hyper-shell-1';
const files = ['/', '/style.css','/app.js','/icons.js','/landscape.svg','/icon-192.png','/icon-512.png',
               '/manifest.webmanifest','/fonts/400Regular.woff','/fonts/700Bold.woff'];
self.addEventListener('install', e => e.waitUntil(caches.open(cacheId).then(c=>c.addAll(files))));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(keys => Promise.all(
  keys.filter(k => k.startsWith('hyper-shell-') && k !== cacheId).map(k => caches.delete(k))
))));
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if(e.request.method !== 'GET' || url.origin !== self.location.origin || !files.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(url.pathname)));
});
