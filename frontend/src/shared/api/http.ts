/** The one way a request reaches the backend: the sign-in cookie and CSRF token, errors as words, the lost
    connection. What is asked lives in client.ts and admin.ts. */
import { getLang } from "@/shared/i18n/lang";
import { csrfHeader, dropSession, getSession, refreshCsrf } from "@/shared/lib/auth";
import { API_BASE as BASE } from "@/shared/lib/env";
import { setConnectionLost } from "@/shared/lib/connection";
import { beginWrite, endWrite } from "@/shared/lib/silent-update";
import {
  networkMessage,
  OTHER_ACCOUNT_MESSAGE,
  statusMessage,
  UPLOAD_TIMEOUT_MS,
} from "@/shared/lib/http-errors";

/** What the server adds for an administrator to an error answer (backend/app/core/errorlog.py). */
export interface ErrorDebug {
  id: number;
  type: string;
  message: string | null;
  route: string | null;
  status: number | null;
  stack: string | null;
}

export class ApiError extends Error {
  /** The code a person can read out to support; the administrator also gets `debug`. */
  requestId?: string;
  debug?: ErrorDebug;
  constructor(
    public status: number,
    public detail: string,
    public unreachable = status === 0,
  ) {
    super(detail);
  }
}

export async function http<R>(path: string, init: RequestInit = {}): Promise<R> {
  const changes = !!init.method && !["GET", "HEAD"].includes(init.method.toUpperCase());
  if (!changes) return send<R>(path, init, false);
  beginWrite(); // a new version waits until the save is done (lib/silent-update.ts)
  try {
    return await send<R>(path, init, false);
  } finally {
    endWrite();
  }
}

async function send<R>(path: string, init: RequestInit, retried: boolean): Promise<R> {
  const upload = init.body instanceof FormData;
  const changes = !!init.method && !["GET", "HEAD"].includes(init.method.toUpperCase());
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      ...(upload ? { signal: AbortSignal.timeout(UPLOAD_TIMEOUT_MS) } : {}),
      ...init,
      credentials: "include",
      headers: {
        ...(upload ? {} : { "Content-Type": "application/json" }),
        "X-Language": getLang(), // the texts of the answer (hints, errors) come in this language
        ...(changes ? csrfHeader() : {}),
        ...init.headers,
      },
    });
  } catch (e) {
    setConnectionLost(true);
    throw new ApiError(0, networkMessage(e, upload)); // «Failed to fetch» tells nobody anything
  }
  if (res.status === 401 && getSession()) dropSession(); // the sign-in cookie expired or was ended elsewhere
  if (!res.ok) {
    const p = await res.json().catch(() => ({}));
    // another tab or the installed app signed in again: the cookie names a new session, this tab's CSRF token is stale
    if (res.status === 403 && p.code === "csrf" && changes && !retried) {
      const now = await refreshCsrf();
      if (now === "same") return send<R>(path, init, true); // the header is read again; an upload gets a new timeout
      if (now === "other") throw new ApiError(403, OTHER_ACCOUNT_MESSAGE); // never save into someone else's account
      if (getSession()) dropSession();
    }
    // a gateway page instead of our own answer: the server was not reached
    const unreachable = [502, 503, 504].includes(res.status) && !p.detail;
    setConnectionLost(unreachable);
    const err = new ApiError(
      res.status,
      statusMessage(res.status, p.detail ?? p.title, Number(res.headers.get("Retry-After"))),
      unreachable,
    );
    err.requestId = typeof p.requestId === "string" ? p.requestId : undefined;
    err.debug = p.debug && typeof p.debug === "object" ? (p.debug as ErrorDebug) : undefined;
    if (err.debug) console.error("[admin] ", err.debug.type, err.debug.route, err.debug.stack);
    throw err;
  }
  setConnectionLost(false);
  return res.json() as Promise<R>;
}
