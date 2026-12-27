// Opens the page without a connection and shows a message when a timer is over. It keeps the page's own files and the
// photos you've seen; the recipes themselves are kept by the page (kept.js). Signing out wipes both.
const FILES = 'dishstash-{{v}}';
const PHOTOS = 'dishstash-photos';
const MOST_PHOTOS = 600;
const OWN = [/* files */];

self.addEventListener('install', (event) => event.waitUntil((async () => {
  const kept = await caches.open(FILES);
  await kept.addAll(OWN);
  await kept.put('/', await fetch('/', { cache: 'no-store', credentials: 'omit' }));
  await self.skipWaiting();
})()));

self.addEventListener('activate', (event) => event.waitUntil((async () => {
  for (const name of await caches.keys()) if (name !== FILES && name !== PHOTOS) await caches.delete(name);
  await self.clients.claim();
})()));

const soon = (request, wait) => fetch(request, { signal: AbortSignal.timeout(wait) });

async function page(request) {
  try {
    return await soon(request, 6000);
  } catch {
    return (await (await caches.open(FILES)).match('/')) ?? Response.error();
  }
}

async function file(request) {
  const kept = await caches.open(FILES);
  const found = await kept.match(request);
  if (found) return found;
  const answer = await fetch(request);
  if (answer.ok) kept.put(request, answer.clone());
  return answer;
}

// a photo's address carries a grant that changes every week; the photo under one name never does
async function photo(request, url) {
  const kept = await caches.open(PHOTOS);
  const found = await kept.match(url.pathname);
  if (found) return found;
  const answer = await fetch(request);
  if (answer.status === 200 && answer.type === 'basic' && !answer.redirected) {
    kept.put(url.pathname, answer.clone()).then(async () => {
      if (Math.random() > 0.05) return;
      const all = await kept.keys();
      for (const old of all.slice(0, Math.max(0, all.length - MOST_PHOTOS))) await kept.delete(old);
    }).catch(() => {}); // no room left: the photo still shows
  }
  return answer;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== location.origin) return;
  if (request.mode === 'navigate') event.respondWith(page(request));
  else if (url.pathname.startsWith('/web/{{v}}/')) event.respondWith(file(request));
  else if (url.pathname.startsWith('/images/')) event.respondWith(photo(request, url));
});

self.addEventListener('push', (event) => {
  let told = {};
  try { told = event.data.json(); } catch { /* shown without its words */ }
  event.waitUntil(self.registration.showNotification(told.title ?? 'Your timer is done', {
    body: told.body ?? '', tag: told.tag, icon: '/web/{{v}}/icons/icon-192.png', requireInteraction: true, vibrate: [300, 150, 300, 150, 300], data: { url: told.url ?? '/' } }));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil((async () => {
    const [open] = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    if (open) return open.focus();
    return self.clients.openWindow(event.notification.data?.url ?? '/');
  })());
});
