/* Service worker of the installed app. Template: scripts/stamp-sw.mjs writes public/sw.js from it with a new
   version on every build (the browser sees an update only when the bytes change).

   It keeps nothing of the user: no API answers, no pages (they carry the CSP nonce), no other hosts.
   Pages come from the network; without it the offline page is shown. Built files with a hash in the name are kept.
   A new version waits until the person presses «Обновить» (src/components/UpdateBanner.tsx). */

const VERSION = "__SW_VERSION__";
const SHELL = `navigator-shell-${VERSION}`;
const ASSETS = `navigator-assets-${VERSION}`;

/* __SW_POLICY__ */

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((cache) => cache.addAll(PRECACHE)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) => Promise.all(staleCaches(names, [SHELL, ASSETS]).map((n) => caches.delete(n)))),
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("fetch", (event) => {
  const route = routeOf(event.request, self.location.origin);
  if (route === "navigate") event.respondWith(page(event.request));
  else if (route === "asset") event.respondWith(asset(event.request));
  else if (route === "share") event.respondWith(share(event.request));
  // everything else goes to the network as if there were no worker
});

async function page(request) {
  try {
    return await fetch(request);
  } catch {
    const offline = await caches.match("/offline.html", { cacheName: SHELL });
    return offline || Response.error();
  }
}

async function asset(request) {
  const cache = await caches.open(ASSETS);
  const kept = await cache.match(request);
  if (kept) return kept;
  const response = await fetch(request);
  if (storable(response)) {
    await cache.put(request, response.clone());
    const keys = await cache.keys();
    for (const old of keys.slice(0, Math.max(0, keys.length - ASSETS_MAX))) await cache.delete(old);
  }
  return response;
}

/** A file sent from another app (manifest share_target): for now the import opens and asks for the file. */
async function share() {
  return Response.redirect("/navigator?tab=transactions&import=1", 303);
}
