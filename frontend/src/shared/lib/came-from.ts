/**
 * Which of our links brought the person: `?src=instagram` (or `utm_source`). The label waits in this browser until the
 * sign-up and goes to the server with it; the server checks it again (backend/app/core/came_from.py). Never the address
 * of the previous page, and nothing is sent for people who do not sign up.
 */
const KEY = "nav.came-from";
const KEEP_MS = 30 * 86_400_000;
const LABEL = /^[a-z0-9][a-z0-9_-]{0,31}$/;

type Kept = { label: string; at: number };

export function labelOf(search: string): string | null {
  const q = new URLSearchParams(search);
  const label = (q.get("src") ?? q.get("utm_source") ?? "").trim().toLowerCase();
  return LABEL.test(label) ? label : null;
}

function kept(now: number): Kept | null {
  try {
    const k = JSON.parse(localStorage.getItem(KEY) ?? "null") as Kept | null;
    return k && LABEL.test(k.label) && now - k.at < KEEP_MS ? k : null;
  } catch {
    return null; // storage is blocked or holds something else
  }
}

/** The first link counts: a later one within 30 days does not replace it. */
export function rememberCameFrom(search = window.location.search, now = Date.now()) {
  const label = labelOf(search);
  if (!label || kept(now)) return;
  try {
    localStorage.setItem(KEY, JSON.stringify({ label, at: now }));
  } catch {
    /* storage is blocked: the sign-up goes without a label */
  }
}

/** For the body of a sign-up: `{ cameFrom }`, or nothing. */
export function cameFrom(now = Date.now()): { cameFrom?: string } {
  const label = kept(now)?.label ?? labelOf(window.location.search);
  return label ? { cameFrom: label } : {};
}
