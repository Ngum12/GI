// Pip's child app service worker. Screens and assets work offline; Pip's replies need the engine.
// Never cached: anything that is not a GET, speech audio (/tts), and the app's and playground's
// APIs (except the boot data and the companion settings, kept so the screens can open offline).

const VERSION = "pip-app-v6";
const SHELL = [
  "/app",
  "/app/manifest.webmanifest",
  "/app/static/app.css",
  "/app/static/app.js",
  "/app/static/grownup.js",
  "/app/static/ears.js",
  "/app/static/notebook.js",
  "/app/static/mat.js",
  "/app/static/mat_model.js",
  "/app/static/icons/icons.svg",
  "/app/static/fonts/Nunito.ttf",
  "/static/companion/companion.js",
  "/static/companion/lipsync.js",
  "/static/companion/reactions.js",
  "/companion-art/icon/gi-app-icon-v2.png",
];
const FRESH_FIRST = ["/app", "/app/api/boot", "/api/companion", "/app/manifest.webmanifest"];
const ASSETS = ["/app/static/", "/static/", "/companion-art/"];

self.addEventListener("install", (e) => {
  e.waitUntil(
    caches.open(VERSION)
      .then((c) => Promise.all(SHELL.map((u) => c.add(u).catch(() => null))))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const path = url.pathname;
  if (FRESH_FIRST.includes(path)) return e.respondWith(freshFirst(req));
  if (ASSETS.some((p) => path.startsWith(p))) return e.respondWith(cacheFirst(req));
  // Everything else (APIs, /tts, exports) goes straight to the network, uncached.
});

async function freshFirst(req) {
  const cache = await caches.open(VERSION);
  try {
    const res = await fetch(req);
    if (res.ok) cache.put(req, res.clone());
    return res;
  } catch (err) {
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return hit;
    throw err;
  }
}

async function cacheFirst(req) {
  const cache = await caches.open(VERSION);
  const hit = await cache.match(req);
  const refresh = fetch(req)
    .then((res) => { if (res.ok) cache.put(req, res.clone()); return res; })
    .catch(() => null);
  return hit || (await refresh) || Response.error();
}
