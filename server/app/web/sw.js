// Keeps the page's own files (never recipes or anything private) so it opens fast and can be installed.
const KEPT = 'dishstash-{{v}}';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => event.waitUntil((async () => {
  for (const name of await caches.keys()) if (name !== KEPT) await caches.delete(name);
  await self.clients.claim();
})()));
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== location.origin || !url.pathname.startsWith('/web/{{v}}/')) return;
  event.respondWith((async () => {
    const kept = await caches.open(KEPT);
    const found = await kept.match(event.request);
    if (found) return found;
    const answer = await fetch(event.request);
    if (answer.ok) kept.put(event.request, answer.clone());
    return answer;
  })());
});
