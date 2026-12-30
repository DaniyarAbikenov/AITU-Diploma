import { getLang, LANGS, type Lang } from "@/shared/i18n/lang";
import { requestOrigin } from "./link-preview";

/**
 * What a search engine needs to know about a public page. Every language has its own address: Russian is the bare
 * one, the others carry `?lang=` (the server renders by it, see shared/i18n/lang.ts). The pages listed here are the
 * ones in public/sitemap.xml; every other page is closed with NOINDEX.
 */
export const INDEXED_PATHS = ["/", "/privacy", "/consent"] as const;
type IndexedPath = (typeof INDEXED_PATHS)[number];

/** Closes a page to search. Not robots.txt: a robot that may not open the page never sees this tag. */
export const NOINDEX = { name: "robots", content: "noindex" } as const;

export const langPath = (path: string, lang: Lang) =>
  lang === "ru" ? path : `${path}?lang=${lang}`;

/** canonical of this language version and hreflang of all of them (head().links). */
export function searchLinks(path: IndexedPath) {
  const origin = requestOrigin();
  return [
    { rel: "canonical", href: origin + langPath(path, getLang()) },
    ...LANGS.map((l) => ({ rel: "alternate", hrefLang: l, href: origin + langPath(path, l) })),
    { rel: "alternate", hrefLang: "x-default", href: origin + path },
  ];
}
