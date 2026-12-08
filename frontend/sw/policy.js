// Pure rules of the service worker. scripts/stamp-sw.mjs copies this file into public/sw.js (without the `export`
// words); src/lib/sw-policy.test.ts imports it as it is. No data of the user is ever kept: only the offline page,
// the icons and the built files whose names carry a content hash.

/** The offline page and the icons, kept from the install on. */
export const PRECACHE = [
  "/offline.html",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/icon-192-maskable.png",
  "/icons/icon-512-maskable.png",
];

/** Built files kept at most; the oldest go first. */
export const ASSETS_MAX = 150;

/** Caches of this app carry the prefix; caches of other versions are removed on activation. */
export const CACHE_PREFIX = "navigator-";

/** /assets/index-B4x9_kQz.js: a built file with a content hash in its name, never changed under the same name. */
const HASHED_ASSET = /^\/assets\/[^/]*[-.][A-Za-z0-9_-]{8,}\.(?:js|mjs|css|woff2?|png|svg|jpe?g|webp|avif|ico)$/;

/** Addresses the worker leaves to the browser whatever the request is: the API, the health check. */
export function isServerPath(pathname) {
  return pathname === "/api" || pathname.startsWith("/api/") || pathname === "/healthz";
}

/**
 * What the worker does with a request: "share" (a PDF sent from another app), "navigate" (a page: network only,
 * the offline page when there is no network), "asset" (a hashed built file: cache first) or null (not touched).
 * `request` needs url, method, mode and headers.has; `origin` is the worker's own origin.
 */
export function routeOf(request, origin) {
  let url;
  try {
    url = new URL(request.url);
  } catch {
    return null;
  }
  if (url.origin !== origin) return null; // the API on another host, fonts, analytics
  if (isServerPath(url.pathname)) return null;
  if (request.method === "POST" && url.pathname === "/share-target") return "share";
  if (request.method !== "GET") return null;
  if (request.headers && request.headers.has("authorization")) return null;
  if (request.mode === "navigate") return "navigate";
  if (!url.search && HASHED_ASSET.test(url.pathname)) return "asset";
  return null;
}

/** Only a complete answer of our own server goes into the cache: no errors, redirects or opaque answers. */
export function storable(response) {
  return !!response && response.status === 200 && response.type === "basic";
}

/** The caches to remove on activation: ours of other versions. */
export function staleCaches(names, keep) {
  return names.filter((n) => n.startsWith(CACHE_PREFIX) && !keep.includes(n));
}
