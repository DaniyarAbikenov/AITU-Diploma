import { useSyncExternalStore } from "react";

/**
 * The installed app: the service worker (public/sw.js, written from sw/sw.js) and its updates.
 * A new version never takes over by itself: the person may be filling in a form. It waits until «Обновить».
 */

type Listener = () => void;
const listeners = new Set<Listener>();
const emit = () => listeners.forEach((l) => l());
const subscribe = (l: Listener) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};

/** The new worker that waits for «Обновить»; null while there is none or after «Позже». */
let waiting: ServiceWorker | null = null;

const HOUR = 60 * 60 * 1000;

type WorkerLike = Pick<ServiceWorker, "state" | "postMessage" | "addEventListener">;
type RegistrationLike = {
  waiting: WorkerLike | null;
  installing: WorkerLike | null;
  addEventListener(type: "updatefound", l: () => void): void;
};

/**
 * Calls `onWaiting` with a new version that is installed and waits while an older one serves this page. The very
 * first install has no older one (`hasController` false) and asks nothing.
 */
export function watchRegistration(
  reg: RegistrationLike,
  hasController: () => boolean,
  onWaiting: (w: WorkerLike) => void,
) {
  if (reg.waiting && hasController()) onWaiting(reg.waiting);
  reg.addEventListener("updatefound", () => {
    const next = reg.installing;
    if (!next) return;
    next.addEventListener("statechange", () => {
      if (next.state === "installed" && hasController()) onWaiting(next);
    });
  });
}

let started = false;

/** Registers the worker: only in a production build and only in a browser that has workers. */
export function registerServiceWorker() {
  if (started || !import.meta.env.PROD || typeof window === "undefined") return;
  if (!("serviceWorker" in navigator)) return;
  started = true;
  const sw = navigator.serviceWorker;
  sw.register("/sw.js", { scope: "/" })
    .then((reg) => {
      watchRegistration(
        reg,
        () => !!sw.controller,
        (w) => {
          waiting = w as ServiceWorker;
          emit();
        },
      );
      const check = () => void reg.update().catch(() => undefined);
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") check();
      });
      setInterval(check, HOUR);
    })
    .catch(() => undefined); // no worker: the site works as before
}

/** «Обновить»: the waiting version takes over, the page reloads once when it does. */
export function applyUpdate() {
  const next = waiting;
  if (!next || typeof navigator === "undefined" || !navigator.serviceWorker) return;
  let reloaded = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (reloaded) return;
    reloaded = true;
    window.location.reload();
  });
  next.postMessage({ type: "SKIP_WAITING" });
}

/** «Позже»: the notice goes away; it comes back with the next visit or the next version. */
export function postponeUpdate() {
  waiting = null;
  emit();
}

/** true while a new version waits for «Обновить». */
export function useUpdateWaiting(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => waiting !== null,
    () => false,
  );
}

/** For tests: a waiting version as if the browser had found one. */
export function _setWaitingForTest(w: ServiceWorker | null) {
  waiting = w;
  emit();
}
