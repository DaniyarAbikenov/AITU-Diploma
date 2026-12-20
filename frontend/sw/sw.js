/* Service worker of the installed app. Template: scripts/stamp-sw.mjs writes public/sw.js from it with a new
   version on every build (the browser sees an update only when the bytes change).

   It keeps nothing of the user: no API answers, no pages (they carry the CSP nonce), no other hosts.
   Pages come from the network; without it the offline page is shown. Built files with a hash in the name are kept.
   A new version waits until the page asks it to take over: at a safe moment, without a question (src/shared/lib/pwa.ts). */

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
      .then((names) =>
        Promise.all(staleCaches(names, [SHELL, ASSETS]).map((n) => caches.delete(n))),
      ),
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

/** A PDF sent from another app (manifest share_target): kept in IndexedDB until the app picks it up after sign-in. */
async function share(request) {
  let problem = "none";
  try {
    const form = await request.formData();
    const file = form.getAll("file").find((f) => typeof f !== "string") || null;
    const head = file ? new Uint8Array(await file.slice(0, 5).arrayBuffer()) : null;
    problem = shareProblem(file, head);
    if (!problem)
      await keepShared({ blob: file, name: file.name, type: file.type, at: Date.now() });
  } catch {
    problem = "none";
  }
  return Response.redirect(shareRedirect(problem), 303);
}

function keepShared(record) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open(SHARE_DB, 1);
    open.onupgradeneeded = () => open.result.createObjectStore(SHARE_STORE);
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const db = open.result;
      const tx = db.transaction(SHARE_STORE, "readwrite");
      tx.objectStore(SHARE_STORE).put(record, SHARE_KEY);
      tx.oncomplete = () => {
        db.close();
        resolve();
      };
      tx.onerror = () => {
        db.close();
        reject(tx.error);
      };
    };
  });
}

// The reminder of the weekly challenge (backend/app/services/push.py). A push carries no data: the text is fixed.
self.addEventListener("push", (event) => {
  event.waitUntil(
    self.registration.showNotification("Челлендж недели", {
      body: "Загляните, сколько осталось до лимита.",
      icon: "/icons/icon-192.png",
      tag: "challenge",
      data: { url: "/navigator?tab=quests&focus=challenge" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/navigator?tab=quests";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((open) => {
      const own = open.find((c) => new URL(c.url).pathname === "/navigator");
      if (!own) return self.clients.openWindow(url);
      // the open window is not reloaded: it opens the view and the block itself (src/shared/lib/pwa.ts)
      own.postMessage({ type: "open-address", url });
      return own.focus();
    }),
  );
});
