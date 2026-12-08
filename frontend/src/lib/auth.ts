import { useSyncExternalStore } from "react";
import type { User } from "@/api/types";
import { isProduction } from "./env";
import { clearSharedFile } from "./shared-file";

// Mock auth: token + profile in sessionStorage (cleared with the tab).
// Real backend should set an httpOnly cookie instead — see docs/decisions.md.
const KEY = "fs_session";
// `back` is the administrator's own session while they work in a user's account (impersonation).
export type Session = { token: string; user: User; onboarded: boolean; back?: Session };
const listeners = new Set<() => void>();
let cache: Session | null | undefined;

function read(): Session | null {
  if (cache !== undefined) return cache;
  try { cache = JSON.parse(sessionStorage.getItem(KEY) ?? "null"); } catch { cache = null; }
  return cache ?? null;
}
function write(s: Session | null) {
  // a statement shared from another app belongs to whoever was signed in when it came: not to the next person,
  // an observer or an administrator working in someone else's account
  if (!s || s.back || s.user.role === "observer") void clearSharedFile();
  cache = s;
  if (s) sessionStorage.setItem(KEY, JSON.stringify(s)); else sessionStorage.removeItem(KEY);
  listeners.forEach((l) => l());
}

export const getToken = () => (typeof window === "undefined" ? null : read()?.token ?? null);

const REAL = isProduction() || (import.meta.env.VITE_API_MODE as string | undefined) === "real";
const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api/v1";

async function authCall(path: string, payload: unknown): Promise<Session> {
  const res = await fetch(BASE + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  const p = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(p.detail ?? p.title ?? res.statusText);
  return { token: p.token, user: p.user, onboarded: p.onboarded };
}

export async function signIn(email: string, password = "", name = "Айгерим") {
  if (REAL) { write(await authCall("/auth/login", { email, password })); return; }
  if (import.meta.env.PROD) throw new Error("Сервер не подключён: вход недоступен. Откройте демо.");
  write({ token: "mock-" + Math.random().toString(36).slice(2), user: { id: "u1", email, name, city: "Алматы", currency: "KZT" }, onboarded: true });
}
export async function register(email: string, name: string, password = "", opts: { consent?: boolean } = {}) {
  if (REAL) { write(await authCall("/auth/register", { email, name, password, consent: !!opts.consent })); return; }
  if (import.meta.env.PROD) throw new Error("Сервер не подключён: вход недоступен. Откройте демо.");
  write({ token: "mock-" + Math.random().toString(36).slice(2), user: { id: "u1", email, name, city: "Алматы", currency: "KZT" }, onboarded: false });
}
export const getSession = () => (typeof window === "undefined" ? null : read());
export const getRole = () => read()?.user.role ?? "user";
export function updateSession(patch: Omit<Partial<Session>, "user"> & { user?: Partial<User> }) {
  const s = read(); if (!s) return;
  write({ ...s, ...patch, user: { ...s.user, ...patch.user } });
}
/** The administrator starts working as `session.user`; their own session is kept to return to. */
export function startImpersonation(session: Omit<Session, "back">) {
  const own = read();
  if (own && !own.back) write({ ...session, back: own });
}
/** Back to the administrator, with a full load so nothing of the user's stays on the screen. */
function returnToAdmin(back: Session) {
  write(back);
  window.location.assign("/admin");
}
/** Ends the session here and on the server (the token stops working even if someone copied it). */
export async function signOut() {
  const token = getToken();
  const back = read()?.back;
  if (back) returnToAdmin(back);
  else write(null);
  if (REAL && token) {
    await fetch(BASE + "/auth/logout", { method: "POST", headers: { Authorization: `Bearer ${token}` }, keepalive: true }).catch(() => undefined);
  }
}
/** The server no longer accepts the token. */
export const dropSession = () => {
  const back = read()?.back;
  if (back) returnToAdmin(back); // the 30 minutes are over
  else write(null);
};
export async function changePassword(current: string, next: string) {
  if (!REAL) return;
  const res = await fetch(BASE + "/auth/password", { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` }, body: JSON.stringify({ current, new: next }) });
  const p = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(p.detail ?? p.title ?? res.statusText);
  write({ token: p.token, user: p.user, onboarded: p.onboarded });
}

/** undefined = not hydrated yet (SSR), null = signed out. */
export function useSession(): Session | null | undefined {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l); },
    () => read(),
    () => undefined,
  );
}
