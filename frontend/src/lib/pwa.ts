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

type WorkerLike = {
  state: string;
  postMessage(message: unknown): void;
  addEventListener(type: "statechange", l: () => void): void;
};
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
          waiting = w as unknown as ServiceWorker;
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

/**
 * «Назад» where an installed window has no back button of its own: one step back, or into the app when the page was
 * the first one of the window (a link from another app, a shortcut).
 */
export function goBack(fallback = "/navigator") {
  if (window.history.length > 1) window.history.back();
  else window.location.assign(fallback);
}

/* ---------- Installing the app ---------- */

type InstallEvent = Event & {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

/** Chrome, Edge, Android: the browser's own install question, kept until the person presses our button. */
let deferred: InstallEvent | null = null;
let installed = false;
/** The navigator allows the notice that appears by itself: signed in, no tour, not someone else's account. */
let nudgeAllowed = false;

export type InstallWay = "prompt" | "ios" | null;

type Env = { ua: string; touchPoints: number; standalone: boolean };

/** Already opened as an installed app: from the home screen or a desktop window. */
export function runsInstalled(): boolean {
  if (typeof window === "undefined") return false;
  const nav = window.navigator as Navigator & { standalone?: boolean };
  return (
    window.matchMedia?.("(display-mode: standalone)").matches === true || nav.standalone === true
  );
}

/** Safari on an iPhone or iPad (an iPad says it is a Mac, but has a touch screen); not Chrome or Firefox on iOS. */
export function isIosSafari(ua: string, touchPoints: number): boolean {
  const apple = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && touchPoints > 1);
  return apple && /Safari\//.test(ua) && !/CriOS|FxiOS|EdgiOS|OPiOS|YaBrowser/.test(ua);
}

/** How this browser installs the app: its own question, the steps for Safari, or not at all. */
export function installWay(env: Env, canPrompt: boolean): InstallWay {
  if (env.standalone) return null;
  if (canPrompt) return "prompt";
  return isIosSafari(env.ua, env.touchPoints) ? "ios" : null;
}

const env = (): Env => ({
  ua: navigator.userAgent,
  touchPoints: navigator.maxTouchPoints ?? 0,
  standalone: runsInstalled(),
});

let listening = false;
/** Starts waiting for the browser's install question; on every page, in every build. */
export function listenForInstall() {
  if (listening || typeof window === "undefined") return;
  listening = true;
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault(); // no mini-bar of the browser: the question comes only from our button
    deferred = e as InstallEvent;
    emit();
  });
  window.addEventListener("appinstalled", () => {
    deferred = null;
    installed = true;
    emit();
  });
}

const currentWay = (): InstallWay =>
  typeof window === "undefined" || installed ? null : installWay(env(), deferred !== null);

export function useInstallWay(): InstallWay {
  return useSyncExternalStore(subscribe, currentWay, () => null);
}

/** Asks the browser's own question; only on a press of the button. */
export async function promptInstall(): Promise<boolean> {
  const e = deferred;
  if (!e) return false;
  deferred = null;
  emit();
  await e.prompt();
  const choice = await e.userChoice.catch(() => ({ outcome: "dismissed" as const }));
  return choice.outcome === "accepted";
}

/* The notice that appears by itself: from the second visit of a signed-in person, «Не сейчас» for 30 days. */
const VISITS_KEY = "navigator.visits";
const COUNTED_KEY = "navigator.visitCounted";
const LATER_KEY = "navigator.installLater";
const LATER_MS = 30 * 24 * 60 * 60 * 1000;

export function shouldNudge(o: { visits: number; laterAt: number | null; now: number }): boolean {
  return o.visits >= 2 && (o.laterAt === null || o.now - o.laterAt >= LATER_MS || o.now < o.laterAt);
}

const readNumber = (key: string) => {
  try {
    const v = Number(window.localStorage.getItem(key));
    return Number.isFinite(v) && v > 0 ? v : null;
  } catch {
    return null;
  }
};

/** One visit per opened tab (or app window) of a signed-in person. */
export function countVisit() {
  try {
    if (window.sessionStorage.getItem(COUNTED_KEY)) return;
    window.sessionStorage.setItem(COUNTED_KEY, "1");
    window.localStorage.setItem(VISITS_KEY, String((readNumber(VISITS_KEY) ?? 0) + 1));
    emit();
  } catch {
    /* no storage: no notice by itself, the button in the profile stays */
  }
}

/** «Не сейчас»: the notice comes back in 30 days. */
export function installLater() {
  try {
    window.localStorage.setItem(LATER_KEY, String(Date.now()));
  } catch {
    /* it then comes back with the next visit */
  }
  nudgeAllowed = false;
  emit();
}

export function allowInstallNudge(allowed: boolean) {
  if (nudgeAllowed === allowed) return;
  nudgeAllowed = allowed;
  emit();
}

const nudgeNow = () =>
  nudgeAllowed &&
  currentWay() !== null &&
  shouldNudge({
    visits: readNumber(VISITS_KEY) ?? 0,
    laterAt: readNumber(LATER_KEY),
    now: Date.now(),
  });

export function useInstallNudge(): boolean {
  return useSyncExternalStore(subscribe, nudgeNow, () => false);
}

/** For tests: as if the browser had offered to install, or as if it was installed. */
export function _setInstallForTest(e: InstallEvent | null, done = false) {
  deferred = e;
  installed = done;
  emit();
}
