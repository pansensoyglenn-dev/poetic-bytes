// Network first, so lessons and ads stay fresh; saved copies are used only when offline.
const CACHE = "poetic-bytes-v1";
self.addEventListener("install", e => e.waitUntil(caches.open(CACHE).then(c => c.add("/")).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return; // never touch ads or other sites
  e.respondWith(
    fetch(e.request).then(res => {
      if (res.status === 200) { const copy = res.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put(e.request, copy))); }
      return res;
    }).catch(async () => (await caches.match(e.request)) || (e.request.mode === "navigate" && await caches.match("/")) || Response.error())
  );
});
