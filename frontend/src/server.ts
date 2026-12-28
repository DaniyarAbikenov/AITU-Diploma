import { langOfRequest, runWithLang } from "@/shared/i18n/lang";
import "@/shared/lib/error-capture";

import { consumeLastCapturedError } from "@/shared/lib/error-capture";
import { renderErrorPage } from "@/shared/lib/error-page";
import { NONCE_HEADER } from "@/shared/lib/csp";

type ServerEntry = {
  fetch: (request: Request, env: unknown, ctx: unknown) => Promise<Response> | Response;
};

let serverEntryPromise: Promise<ServerEntry> | undefined;

async function getServerEntry(): Promise<ServerEntry> {
  if (!serverEntryPromise) {
    serverEntryPromise = import("@tanstack/react-start/server-entry").then(
      (m) => (m.default ?? m) as ServerEntry,
    );
  }
  return serverEntryPromise;
}

// h3 swallows in-handler throws into a normal 500 Response with body
// {"unhandled":true,"message":"HTTPError"} — try/catch alone never fires for those.
/** Protective headers of every page. In development the dev server needs inline evaluation and a socket. */
function withSecurityHeaders(response: Response, nonce: string, miniApp = false): Response {
  if (!import.meta.env.PROD) return response;
  const api = import.meta.env.VITE_API_URL as string | undefined;
  const origin = api?.startsWith("http") ? " " + new URL(api).origin : "";
  // Google Analytics only when the build has a measurement id (see lib/analytics.ts)
  const ga = import.meta.env.VITE_GA_ID ? " https://www.googletagmanager.com" : "";
  const gaSend = ga
    ? " https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com"
    : "";
  const csp = [
    "default-src 'self'",
    // inline scripts run only with the nonce of this response; styles stay inline (React, charts)
    // the Mini App page loads Telegram's own script (telegram.org/js/telegram-web-app.js), no other page does
    // 'wasm-unsafe-eval': only compiling WebAssembly (the statement reader, public/parse/), never eval of text
    `script-src 'self' 'nonce-${nonce}' 'wasm-unsafe-eval'${ga}${miniApp ? " https://telegram.org" : ""}`,
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob:", // blob: the picked profile photo before it is shrunk
    `connect-src 'self'${origin}${gaSend}`,
    "worker-src 'self'", // public/sw.js of the installed app
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    // only the Mini App page may sit inside Telegram's frame (Telegram Web); everything else stays unframeable
    miniApp
      ? "frame-ancestors https://web.telegram.org https://*.telegram.org"
      : "frame-ancestors 'none'",
  ].join("; ");
  const headers = new Headers(response.headers);
  headers.set("Content-Security-Policy", csp);
  headers.set("X-Content-Type-Options", "nosniff");
  if (miniApp) headers.delete("X-Frame-Options");
  else headers.set("X-Frame-Options", "DENY");
  headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
  headers.set("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()");
  headers.set("Strict-Transport-Security", "max-age=31536000; includeSubDomains");
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

async function normalizeCatastrophicSsrResponse(response: Response): Promise<Response> {
  if (response.status < 500) return response;
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) return response;

  const body = await response.clone().text();
  if (!isH3SwallowedErrorBody(body)) return response;

  console.error(consumeLastCapturedError() ?? new Error(`h3 swallowed SSR error: ${body}`));
  return new Response(renderErrorPage(), {
    status: 500,
    headers: { "content-type": "text/html; charset=utf-8" },
  });
}

function isH3SwallowedErrorBody(body: string): boolean {
  try {
    const payload = JSON.parse(body) as { unhandled?: unknown; message?: unknown };
    return payload.unhandled === true && payload.message === "HTTPError";
  } catch {
    return false;
  }
}

/** The address of the Telegram Mini App and nothing else (`/tg`, `/tg/...`). */
const isMiniAppPath = (pathname: string) => pathname === "/tg" || pathname.startsWith("/tg/");

export default {
  async fetch(request: Request, env: unknown, ctx: unknown) {
    // a PDF shared from another app before the service worker took over: open the import, do not read the body
    if (request.method === "POST" && new URL(request.url).pathname === "/share-target")
      return new Response(null, {
        status: 303,
        headers: { Location: "/navigator?tab=transactions&import=1", "Cache-Control": "no-store" },
      });
    const nonce = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))));
    try {
      request.headers.set(NONCE_HEADER, nonce); // read by getRouter; replaces what a client sent
      const handler = await getServerEntry();
      // everything rendered for this request speaks its language (cookie nav_lang or ?lang=, see shared/i18n/lang.ts)
      const response = await runWithLang(langOfRequest(request), () =>
        handler.fetch(request, env, ctx),
      );
      return withSecurityHeaders(
        await normalizeCatastrophicSsrResponse(response),
        nonce,
        isMiniAppPath(new URL(request.url).pathname),
      );
    } catch (error) {
      console.error(error);
      return withSecurityHeaders(
        new Response(renderErrorPage(), {
          status: 500,
          headers: { "content-type": "text/html; charset=utf-8" },
        }),
        nonce,
      );
    }
  },
};
