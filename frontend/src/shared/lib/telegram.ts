import { useEffect } from "react";
import { API_BASE } from "./env";

/** The part of Telegram's WebApp object this app uses (https://core.telegram.org/bots/webapps). */
export type TelegramWebApp = {
  initData: string;
  initDataUnsafe?: { user?: { language_code?: string } };
  themeParams: Record<string, string | undefined>;
  colorScheme?: "light" | "dark";
  ready: () => void;
  expand: () => void;
  close: () => void;
  disableVerticalSwipes?: () => void;
  setHeaderColor?: (color: string) => void;
  setBackgroundColor?: (color: string) => void;
  openLink: (url: string) => void;
  BackButton?: {
    show: () => void;
    hide: () => void;
    onClick: (f: () => void) => void;
    offClick: (f: () => void) => void;
  };
  HapticFeedback?: {
    notificationOccurred: (kind: "success" | "error" | "warning") => void;
    impactOccurred?: (style: "light" | "medium" | "heavy") => void;
  };
  /** height of what the Mini App can see now (the keyboard takes its part); changes with `viewportChanged` */
  viewportHeight?: number;
  onEvent?: (name: string, f: () => void) => void;
  offEvent?: (name: string, f: () => void) => void;
};
declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

const FLAG = "tg_miniapp";
const SDK = "https://telegram.org/js/telegram-web-app.js";

export const webApp = (): TelegramWebApp | null =>
  (typeof window === "undefined" ? null : window.Telegram?.WebApp) ?? null;

/** Opened inside Telegram: the SDK has data signed by Telegram, or this tab was opened that way a moment ago. */
export function isMiniApp(): boolean {
  if (typeof window === "undefined") return false;
  if (webApp()?.initData) return true;
  try {
    return sessionStorage.getItem(FLAG) === "1";
  } catch {
    return false;
  }
}

/** Loads Telegram's script (only the /tg page does; the server allows it only there). Resolves with the WebApp or null. */
export function loadTelegram(): Promise<TelegramWebApp | null> {
  if (typeof document === "undefined") return Promise.resolve(null);
  if (webApp()) return Promise.resolve(webApp());
  return new Promise((resolve) => {
    const s = document.createElement("script");
    s.src = SDK;
    s.async = true;
    s.onload = () => resolve(webApp());
    s.onerror = () => resolve(null);
    document.head.appendChild(s);
  });
}

/** Takes the colours of the person's Telegram, opens the app to full height and says it is ready. */
export function prepareWebApp(app: TelegramWebApp) {
  try {
    sessionStorage.setItem(FLAG, "1");
  } catch {
    /* private mode: only the worker check is lost */
  }
  app.ready();
  app.expand();
  app.disableVerticalSwipes?.(); // a swipe down must not close the app while a form is filled
  const bg = app.themeParams.bg_color;
  if (bg) {
    document.documentElement.style.setProperty("--tg-bg", bg);
    app.setBackgroundColor?.(bg);
    app.setHeaderColor?.(bg);
  }
  document.documentElement.dataset.tg = app.colorScheme ?? "light";
}

let token: string | null = null;
let patched = false;

/** Inside Telegram's frame the cookie does not travel, so the session is a Bearer token kept in memory only: every
 * request to our API carries it, and a page opened again signs in again from the data Telegram signs. */
export function installBearer(t: string) {
  token = t;
  if (patched || typeof window === "undefined") return;
  patched = true;
  const original = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (token && url.startsWith(API_BASE)) {
      const headers = new Headers(
        init?.headers ?? (input instanceof Request ? input.headers : undefined),
      );
      if (!headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`);
      return original(input, { ...init, headers });
    }
    return original(input, init);
  };
}

export const haptic = (kind: "success" | "error" | "warning") =>
  webApp()?.HapticFeedback?.notificationOccurred(kind);

/** Telegram's own back arrow in the header of the Mini App: shown while `back` is given, calls it. Outside Telegram nothing happens. */
export function useTelegramBack(back: (() => void) | null) {
  useEffect(() => {
    const button = webApp()?.BackButton;
    if (!button || !back) return;
    button.onClick(back);
    button.show();
    return () => {
      button.offClick(back);
      button.hide();
    };
  }, [back]);
}
