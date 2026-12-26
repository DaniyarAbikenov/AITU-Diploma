/**
 * The language of the interface: Russian (default), Kazakh, English.
 *
 * Where it is kept: localStorage (`nav.lang`) and a cookie of the same name, so the server renders the page in the
 * same language the browser will hydrate with. On the server the language of the request is carried by
 * AsyncLocalStorage (server.ts wraps each request in `runWithLang`); where that is not available the server speaks
 * Russian. The account keeps its own copy too (users.language): the bot's messages need it when nobody is on the site.
 * Every request to the API carries it in the `X-Language` header (shared/api/http.ts).
 */
export const LANGS = ["ru", "kk", "en"] as const;
export type Lang = (typeof LANGS)[number];
export const DEFAULT_LANG: Lang = "ru";
export const LANG_KEY = "nav.lang";
export const LANG_COOKIE = "nav_lang";

/** Names of the languages in themselves (the switcher shows them as they are, in every interface language). */
export const LANG_NAMES: Record<Lang, string> = { ru: "Русский", kk: "Қазақша", en: "English" };
const LOCALES: Record<Lang, string> = { ru: "ru-RU", kk: "kk-KZ", en: "en-US" };

export const isLang = (v: unknown): v is Lang =>
  typeof v === "string" && (LANGS as readonly string[]).includes(v);

/** "kk-KZ", "kz", "EN_us" → "kk", "kk", "en"; anything else → null. */
export function normalizeLang(code: string | null | undefined): Lang | null {
  const c = (code ?? "").toLowerCase().replace("_", "-").split("-")[0];
  if (c === "kz") return "kk";
  return isLang(c) ? c : null;
}

type Store = { getStore(): Lang | undefined; run<T>(lang: Lang, fn: () => T): T };
let store: Store | null | undefined;
function serverStore(): Store | null {
  if (store !== undefined) return store;
  try {
    const proc = (globalThis as { process?: { getBuiltinModule?: (n: string) => unknown } })
      .process;
    const mod = proc?.getBuiltinModule?.("node:async_hooks") as
      | {
          AsyncLocalStorage: new () => {
            getStore(): Lang | undefined;
            run<T>(l: Lang, f: () => T): T;
          };
        }
      | undefined;
    store = mod ? new mod.AsyncLocalStorage() : null;
  } catch {
    store = null;
  }
  return store;
}

/** Server: everything the callback renders (also after an await) speaks `lang`. */
export function runWithLang<T>(lang: Lang, fn: () => T): T {
  const s = serverStore();
  return s ? s.run(lang, fn) : fn();
}

/** The language named by the request: `?lang=` (links from the bot), then the cookie. */
export function langOfRequest(request: Request): Lang {
  const url = new URL(request.url);
  const fromUrl = normalizeLang(url.searchParams.get("lang"));
  if (fromUrl) return fromUrl;
  const m = /(?:^|;\s*)nav_lang=([a-z]{2})/.exec(request.headers.get("cookie") ?? "");
  return normalizeLang(m?.[1]) ?? DEFAULT_LANG;
}

function readClient(): Lang {
  try {
    const q = normalizeLang(new URLSearchParams(location.search).get("lang"));
    if (q) {
      writeClient(q);
      return q;
    }
    const s = normalizeLang(localStorage.getItem(LANG_KEY));
    if (s) return s;
  } catch {
    /* storage is blocked (a frame, a private tab): the cookie below may still be there */
  }
  const m = /(?:^|;\s*)nav_lang=([a-z]{2})/.exec(document.cookie);
  return normalizeLang(m?.[1]) ?? DEFAULT_LANG;
}

function writeClient(lang: Lang) {
  try {
    localStorage.setItem(LANG_KEY, lang);
  } catch {
    /* see readClient */
  }
  // SameSite=None; Secure would be needed inside Telegram's frame, but there the stored copy and ?lang= are enough
  document.cookie = `${LANG_COOKIE}=${lang}; Path=/; Max-Age=31536000; SameSite=Lax`;
}

let current: Lang | undefined;
const listeners = new Set<() => void>();

/** The language of the interface right now (cheap: read once per page on the client). */
export function getLang(): Lang {
  if (typeof window === "undefined") return serverStore()?.getStore() ?? DEFAULT_LANG;
  return (current ??= readClient());
}

/** Has this device ever been given a language (by the person, by a link from the bot, by the account)? */
export function hasStoredLang(): boolean {
  if (typeof window === "undefined") return false;
  try {
    if (normalizeLang(localStorage.getItem(LANG_KEY))) return true;
  } catch {
    /* blocked */
  }
  return /(?:^|;\s*)nav_lang=[a-z]{2}/.test(document.cookie);
}

/** Remembers the language here. Texts already on the screen change after a reload (see `switchLang`). */
export function rememberLang(lang: Lang) {
  current = lang;
  writeClient(lang);
  if (typeof document !== "undefined") document.documentElement.lang = lang;
  listeners.forEach((f) => f());
}

export function subscribeLang(f: () => void) {
  listeners.add(f);
  return () => void listeners.delete(f);
}

/** BCP 47 tag for Intl and toLocale…String. */
export const localeOf = (lang: Lang = getLang()) => LOCALES[lang];

/** The language of a Telegram user (`language_code` of initDataUnsafe.user) when it is one of ours. */
export const fromTelegram = (code: string | undefined) => normalizeLang(code);

/** Words after a number: Russian has three forms, Kazakh and English two (the second is for 1 only in English). */
export function plural(
  n: number,
  forms: { one: string; few?: string; many: string },
  lang: Lang = getLang(),
): string {
  if (lang === "ru") {
    const a = Math.abs(n) % 100,
      b = a % 10;
    if (a > 10 && a < 20) return forms.many;
    if (b > 1 && b < 5) return forms.few ?? forms.many;
    if (b === 1) return forms.one;
    return forms.many;
  }
  if (lang === "kk") return forms.many; // a noun after a number stays singular: «5 күн»
  return Math.abs(n) === 1 ? forms.one : forms.many;
}
