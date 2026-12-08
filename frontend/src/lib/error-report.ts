/**
 * Crashes of the page go to our own server (/client-errors), which passes them to the error collector.
 * Only the error type, the positions in our code and the page name leave the browser: never the message, which may
 * quote what the person typed or sees.
 */
import { getToken } from "./auth";
import { isProduction } from "./env";

const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "/api/v1";
const MAX_PER_VISIT = 5;
const sent = new Set<string>();

export type Frame = { filename: string; function: string; lineno: number; colno: number };

/** Chrome "at fn (url:1:2)" and Safari/Firefox "fn@url:1:2". Lines of the message do not match either form. */
export function frames(stack: string): Frame[] {
  const out: Frame[] = [];
  for (const line of stack.split("\n")) {
    const m =
      /^\s*at (?:(?:async |new )?([\w.$<>[\] ]+?) \()?https?:\/\/[^/\s]+(\/[\w./-]+)(?:\?[^:\s]*)?:(\d+):(\d+)\)?\s*$/.exec(
        line,
      ) ??
      /^\s*([\w.$<>]*)(?:\/<)*@https?:\/\/[^/\s]+(\/[\w./-]+)(?:\?[^:\s]*)?:(\d+):(\d+)\s*$/.exec(line);
    if (m)
      out.push({
        function: (m[1] || "?").slice(0, 80),
        filename: m[2].slice(-120),
        lineno: Number(m[3]),
        colno: Number(m[4]),
      });
  }
  return out.slice(0, 30).reverse(); // the collector expects the place of the throw last
}

export function describe(error: unknown, path: string) {
  const e = error instanceof Error ? error : null;
  const name = e && /^[A-Za-z]\w{0,59}$/.test(e.name) ? e.name : "NonError";
  // a path part with a digit is an id
  const page = path
    .split("/")
    .map((p) => (/^[a-z-]*$/.test(p) ? p : "-"))
    .join("/")
    .slice(0, 80);
  return { name, page: page || "/", frames: frames(e?.stack ?? "") };
}

export function reportError(error: unknown) {
  if (typeof window === "undefined" || !isProduction() || sent.size >= MAX_PER_VISIT) return;
  // a refusal or a lost connection is an answer, not a crash; the server reports its own failures
  if (error instanceof Error && (error.constructor.name === "ApiError" || "status" in error)) return;
  const report = describe(error, window.location.pathname);
  const key = JSON.stringify(report);
  if (sent.has(key)) return;
  sent.add(key);
  const token = getToken();
  void fetch(BASE + "/client-errors", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: key,
    keepalive: true,
  }).catch(() => {});
}

/** Errors nobody caught. Returns the way to stop watching. */
export function watchErrors() {
  const onError = (e: ErrorEvent) => {
    if (e.error) reportError(e.error); // without an error object it is another origin's script or a resource
  };
  const onRejection = (e: PromiseRejectionEvent) => reportError(e.reason);
  window.addEventListener("error", onError);
  window.addEventListener("unhandledrejection", onRejection);
  return () => {
    window.removeEventListener("error", onError);
    window.removeEventListener("unhandledrejection", onRejection);
  };
}
