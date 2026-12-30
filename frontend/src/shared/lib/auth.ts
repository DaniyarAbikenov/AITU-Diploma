import { API_BASE } from "@/shared/lib/env";
import { cameFrom } from "./came-from";
import { getPasskey } from "./passkeys";
import { useSyncExternalStore } from "react";
import type { User } from "@/shared/api/types";
import { isProduction } from "./env";
import { clearSharedFile } from "./shared-file";

// The sign-in itself is an httpOnly cookie set by the server (ADR-0005): no script of the page can read it, so none can
// carry it away. Kept here, per tab in sessionStorage, is only who is signed in and the CSRF token of that session,
// which every changing request repeats in X-CSRF-Token. A tab or the installed app opened later asks the server
// (GET /auth/session): the cookie lasts 30 days and is extended while the person uses the app.
const KEY = "fs_session";
/** `back`: an administrator works in this user's account (impersonation); their own sign-in waits on the server. */
export type Session = { user: User; onboarded: boolean; back?: boolean; csrf?: string };
type AuthAnswer = { user: User; onboarded: boolean; csrf: string; impersonating?: boolean };
const listeners = new Set<() => void>();
let cache: Session | null | undefined;
let restoring: Promise<Session | null> | null = null;
let mockBack: Session | null = null; // the mock API has no server to keep the administrator's sign-in

const REAL = isProduction() || (import.meta.env.VITE_API_MODE as string | undefined) === "real";

const toSession = (p: AuthAnswer): Session => ({
  user: p.user,
  onboarded: p.onboarded,
  csrf: p.csrf,
  ...(p.impersonating ? { back: true } : {}),
});

/** undefined: not known yet (server render, or the server is being asked). */
function read(): Session | null | undefined {
  if (cache !== undefined) return cache;
  if (typeof window === "undefined") return undefined;
  let kept: (Session & { token?: string }) | null = null;
  try {
    kept = JSON.parse(sessionStorage.getItem(KEY) ?? "null");
  } catch {
    kept = null;
  }
  if (!REAL) return (cache = kept);
  if (kept && !kept.token) return (cache = kept);
  // nothing in this tab, or a tab signed in before the cookie (its Bearer token moves into the cookie once)
  void restore(kept?.token);
  return undefined;
}

function write(s: Session | null) {
  // a statement shared from another app belongs to whoever was signed in when it came: not to the next person,
  // an observer or an administrator working in someone else's account
  if (!s || s.back || s.user.role === "observer") void clearSharedFile();
  cache = s;
  restoring = null;
  if (s) sessionStorage.setItem(KEY, JSON.stringify(s));
  else sessionStorage.removeItem(KEY);
  listeners.forEach((l) => l());
}

function restore(legacyToken?: string): Promise<Session | null> {
  if (restoring) return restoring;
  const asked = (async () => {
    try {
      if (legacyToken) {
        await fetch(API_BASE + "/auth/cookie", {
          method: "POST",
          credentials: "include",
          headers: { Authorization: `Bearer ${legacyToken}` },
        });
      }
      const res = await fetch(API_BASE + "/auth/session", { credentials: "include" });
      return res.ok ? toSession(await res.json()) : null;
    } catch {
      return null; // the server cannot be reached: signed out here, the sign-in page says the rest
    }
  })();
  restoring = asked;
  void asked.then((s) => {
    if (restoring === asked) write(s); // unless someone signed in or out meanwhile
  });
  return asked;
}

/** Who is signed in, once it is known (route guards). */
export function sessionReady(): Promise<Session | null> {
  const s = read();
  return s !== undefined ? Promise.resolve(s) : (restoring ?? Promise.resolve(null));
}

let refreshing: Promise<"same" | "other" | "none"> | null = null;
/** The cookie is shared by every tab and the installed app: when one of them signs in again (or changes the password,
 * or an administrator starts or ends working as someone), the session changes and this tab's CSRF token goes stale.
 * Asks the server which session the cookie holds now. "same": the same person (and the same administrator mode) —
 * the tab takes the new token and may repeat its request; "other": someone else — nothing is kept, nothing repeated;
 * "none": no session at all. Calls at the same time share one question. */
export function refreshCsrf(): Promise<"same" | "other" | "none"> {
  if (refreshing) return refreshing;
  const asked = (async () => {
    try {
      const res = await fetch(API_BASE + "/auth/session", {
        credentials: "include",
        cache: "no-store",
      });
      if (!res.ok) return "none" as const;
      const fresh = toSession(await res.json());
      const mine = read();
      if (!mine || fresh.user.id !== mine.user.id || !!fresh.back !== !!mine.back)
        return "other" as const;
      write({ ...mine, ...fresh, user: { ...mine.user, ...fresh.user } });
      return "same" as const;
    } catch {
      return "none" as const;
    }
  })();
  refreshing = asked;
  void asked.finally(() => {
    if (refreshing === asked) refreshing = null;
  });
  return asked;
}

/** The header every changing request to the API carries (the cookie alone does not prove the page is ours). */
export const csrfHeader = (): Record<string, string> => {
  const t = typeof window === "undefined" ? undefined : read()?.csrf;
  return t ? { "X-CSRF-Token": t } : {};
};

async function authCall(
  path: string,
  payload: unknown,
  headers: Record<string, string> = {},
): Promise<Session> {
  const res = await fetch(API_BASE + path, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(payload),
  });
  const p = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(p.detail ?? p.title ?? res.statusText);
  return toSession(p);
}

export async function signIn(email: string, password = "", name = "Айгерим") {
  if (REAL) {
    write(await authCall("/auth/login", { email, password }));
    return;
  }
  if (import.meta.env.PROD) throw new Error("Сервер не подключён: вход недоступен. Откройте демо.");
  write({ user: { id: "u1", email, name, city: "Алматы", currency: "KZT" }, onboarded: true });
}
/** Signs in with a passkey (Face ID, fingerprint, screen lock): the device says who it is, no e-mail or password. */
export async function signInWithPasskey() {
  const o = await fetch(API_BASE + "/auth/passkey/options", {
    method: "POST",
    credentials: "include",
  });
  const asked = await o.json().catch(() => ({}));
  if (!o.ok) throw new Error(asked.detail ?? asked.title ?? o.statusText);
  const credential = await getPasskey(asked.options);
  write(await authCall("/auth/passkey/login", { challengeId: asked.challengeId, credential }));
}
export async function register(
  email: string,
  name: string,
  password = "",
  opts: { consent?: boolean } = {},
) {
  if (REAL) {
    write(
      await authCall("/auth/register", {
        email,
        name,
        password,
        consent: !!opts.consent,
        ...cameFrom(),
      }),
    );
    return;
  }
  if (import.meta.env.PROD) throw new Error("Сервер не подключён: вход недоступен. Откройте демо.");
  write({ user: { id: "u1", email, name, city: "Алматы", currency: "KZT" }, onboarded: false });
}
/** A person Google vouched for gives the consent and gets an account; the answer carries the session cookie. */
export async function completeOauth(ticket: string, consent: boolean) {
  if (!REAL) throw new Error("Сервер не подключён");
  write(await authCall("/auth/oauth/complete", { ticket, consent, ...cameFrom() }));
}
/** The Mini App signs in with a Bearer token it keeps in memory (shared/lib/telegram.ts): the page only takes the answer. */
export function adoptSession(p: AuthAnswer) {
  write(toSession(p));
}
export const getSession = () => (typeof window === "undefined" ? null : (read() ?? null));
export const getRole = () => read()?.user.role ?? "user";
export function updateSession(patch: Omit<Partial<Session>, "user"> & { user?: Partial<User> }) {
  const s = read();
  if (!s) return;
  write({ ...s, ...patch, user: { ...s.user, ...patch.user } });
}
/** The administrator starts working as `session.user` (the server has already set the cookies). */
export function startImpersonation(session: Omit<Session, "back">) {
  const own = read();
  if (!own || own.back) return;
  if (!REAL) mockBack = own;
  write({ ...session, back: true });
}
/** Back to the administrator, with a full load so nothing of the user's stays on the screen. */
async function returnToAdmin() {
  let own: Session | null = null;
  if (REAL) {
    own = await authCall("/auth/back", {}).catch(() => null);
  } else {
    own = mockBack;
    mockBack = null;
  }
  write(own);
  window.location.assign(own ? "/admin" : "/login");
}
/** Ends the session here and on the server (the cookie stops working even if someone copied it). */
export async function signOut() {
  const s = read();
  if (s?.back) return returnToAdmin();
  const headers = csrfHeader();
  write(null);
  if (REAL && s) {
    await fetch(API_BASE + "/auth/logout", {
      method: "POST",
      credentials: "include",
      headers,
      keepalive: true,
    }).catch(() => undefined);
  }
}
/** The server no longer accepts the session. */
export const dropSession = () => {
  if (read()?.back)
    void returnToAdmin(); // the 30 minutes are over
  else write(null);
};
export async function changePassword(current: string, next: string) {
  if (!REAL) return;
  write(await authCall("/auth/password", { current, new: next }, csrfHeader()));
}

/** undefined = not known yet (server render, or the server is being asked), null = signed out. */
export function useSession(): Session | null | undefined {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => read(),
    () => undefined,
  );
}
