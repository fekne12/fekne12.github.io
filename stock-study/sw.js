const CACHE = "stock-study-v1.2.2"; /* APP_VERSION과 동기화 */
const ASSETS = ["./", "index.html", "manifest.webmanifest", "icon.svg", "symbols.json"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys =>
    Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
  ).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  /* index.html은 항상 Network-First: 새 버전이 캐시에 붙잡히지 않게 */
  const networkFirst = e.request.mode === "navigate" ||
    url.pathname.endsWith("/") ||
    /\/(index\.html|icon\.svg|quotes\.json|symbols\.json)$/.test(url.pathname);
  if (networkFirst) {
    e.respondWith(
      fetch(e.request).then(res => {
        const copy = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, copy));
        return res;
      }).catch(() => caches.match(e.request, { ignoreSearch: true }))
    );
    return;
  }
  e.respondWith(
    caches.match(e.request).then(hit => hit || fetch(e.request).then(res => {
      const copy = res.clone();
      caches.open(CACHE).then(c => c.put(e.request, copy));
      return res;
    }))
  );
});
