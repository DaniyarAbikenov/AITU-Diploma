/**
 * Google Analytics 4. Nothing is loaded unless the build has VITE_GA_ID, and nothing is sent unless a signed-in person
 * agreed to it. Only fixed names leave the browser: the screen, the step, the bank chosen from our list, a duration.
 * Never the real address (it can carry ids and search text), never a user id, amounts, names or texts.
 */
import { CONSENT_VERSION } from "@/shared/i18n/legal";
import { getSession, type Session } from "./auth";

declare global {
  interface Window {
    dataLayer?: unknown[];
    gtag?: (...args: unknown[]) => void;
  }
}

export const gaId = (): string | null => {
  const id = (import.meta.env.VITE_GA_ID as string | undefined) ?? "";
  return /^G-[A-Z0-9]{4,20}$/.test(id) ? id : null;
};

export type Choice = "on" | "off" | null;
const key = (userId: string) => `fln-analytics.${userId}`;

export function readChoice(userId: string): Choice {
  try {
    const v = localStorage.getItem(key(userId));
    return v === "on" || v === "off" ? v : null;
  } catch {
    return "off"; // nowhere to remember a refusal: send nothing
  }
}

/** The refusal or permission of this person in this browser. Without one, the accepted text of consent decides. */
export function allowed(s: Session | null): boolean {
  if (!s || s.back) return false; // signed out, or an administrator working in someone's account
  const choice = readChoice(s.user.id);
  return choice === "on" || (choice === null && s.user.consentVersion === CONSENT_VERSION);
}

const listeners = new Set<() => void>();
export const onChoice = (l: () => void) => {
  listeners.add(l);
  return () => {
    listeners.delete(l);
  };
};

export function setChoice(userId: string, choice: "on" | "off") {
  try {
    localStorage.setItem(key(userId), choice);
  } catch {
    return;
  }
  if (choice === "off") dropCookies();
  syncAnalytics();
  listeners.forEach((l) => l());
}

function dropCookies() {
  for (const c of document.cookie.split(";")) {
    const name = c.split("=")[0].trim();
    if (name === "_ga" || name.startsWith("_ga_")) document.cookie = `${name}=; Max-Age=0; path=/`;
  }
}

/** The address Google is told instead of the real one. */
const place = (screen: string) => ({
  page_location: `${window.location.origin}/s/${screen}`,
  page_title: screen,
  page_referrer: "",
});

let started: string | null = null;

function start(id: string) {
  if (started === id) return;
  started = id;
  window.dataLayer = window.dataLayer ?? [];
  window.gtag = function gtag() {
    // gtag.js reads the `arguments` object itself, an array would be ignored
    // eslint-disable-next-line prefer-rest-params
    window.dataLayer!.push(arguments);
  };
  window.gtag("consent", "default", {
    analytics_storage: "granted",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  });
  window.gtag("js", new Date());
  window.gtag("set", place("app"));
  window.gtag("config", id, {
    send_page_view: false,
    allow_google_signals: false,
    allow_ad_personalization_signals: false,
    cookie_domain: "none",
    cookie_expires: 60 * 24 * 3600,
  });
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${id}`;
  document.head.appendChild(script); // blocked or offline: the events just stay in the page
}

/** Turns sending on or off for the person and the page that are here now. Returns whether it is on. */
export function syncAnalytics(): boolean {
  const id = gaId();
  if (!id || typeof window === "undefined") return false;
  const on = allowed(getSession()) && !window.location.pathname.startsWith("/admin");
  (window as unknown as Record<string, boolean>)[`ga-disable-${id}`] = !on;
  if (on) start(id);
  return on;
}

type Params = Record<string, string | number>;

export function track(event: string, params: Params = {}) {
  try {
    if (syncAnalytics()) window.gtag!("event", event, params);
  } catch {
    // statistics never get in the way of the app
  }
}

/** A screen was opened. `name` is one of our own fixed names, never anything the person typed. */
export function trackScreen(name: string) {
  try {
    if (!syncAnalytics()) return;
    window.gtag!("set", place(name));
    window.gtag!("event", "page_view");
  } catch {
    // as above
  }
}
