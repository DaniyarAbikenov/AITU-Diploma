/** Readable reasons for failed requests. The browser itself only says «Failed to fetch» when the connection breaks
 * or an answer has no CORS headers (a proxy error page, a host that ran out of memory); say what is likely instead. */

import { ru } from "@/shared/i18n/ru";

const t = ru.netErrors;

export const MAX_UPLOAD_MB = 10;
/** A free host may need a minute to wake up and then parse a long statement slowly. */
export const UPLOAD_TIMEOUT_MS = 150_000;

export function uploadSizeError(file: { size: number }): string | null {
  if (file.size <= MAX_UPLOAD_MB * 1024 * 1024) return null;
  const mb = (file.size / (1024 * 1024)).toFixed(1).replace(".", ",");
  return t.tooLarge(mb, MAX_UPLOAD_MB);
}

export function networkMessage(err: unknown, upload: boolean): string {
  const name = (err as { name?: string } | null)?.name;
  if (name === "TimeoutError" || name === "AbortError") {
    return upload ? t.uploadSlow : t.slow;
  }
  return upload ? t.uploadNoAnswer : t.noAnswer;
}

/** Another tab or the installed app signed in as someone else: this page must not save into that account. */
export const OTHER_ACCOUNT_MESSAGE = t.otherAccount;

/** `detail` is the server's own message (problem+json); it wins when the server wrote one in a body we could read. */
export function statusMessage(
  status: number,
  detail: string | undefined,
  retryAfter: number,
): string {
  if (status === 413) return detail || t.tooLargeRequest(MAX_UPLOAD_MB);
  if (status === 429) return t.tooMany(retryAfter > 0 ? Math.ceil(retryAfter / 60) : 0);
  if (detail) return detail;
  if (status === 502 || status === 503 || status === 504) return t.unavailable;
  if (status >= 500) return t.failed;
  return t.status(status);
}
