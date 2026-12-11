// BinWise service worker: the app shell and the waste guide work offline.
// The server fills in VERSION (a hash of the frontend files) and ASSETS, so every deploy refreshes the cache.
const VERSION = "__VERSION__";
const ASSETS = __ASSETS__;
const CACHE = `binwise-${VERSION}`;

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(["/", ...ASSETS])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith("binwise-") && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;  // other sites: browser default
  if (url.pathname.startsWith("/api/")) return;                            // live data and accounts: never cached here
  if (req.mode === "navigate") {
    // Page loads: try the network (fresh deploys), fall back to the cached shell offline.
    event.respondWith(fetch(req).catch(() => caches.match("/")));
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    // App files: served from the cache instantly, refreshed in the background.
    event.respondWith(caches.open(CACHE).then(async (cache) => {
      const hit = await cache.match(req, { ignoreSearch: true });
      const fresh = fetch(req).then((res) => { if (res.ok) cache.put(req, res.clone()); return res; }).catch(() => hit);
      return hit || fresh;
    }));
  }
});
