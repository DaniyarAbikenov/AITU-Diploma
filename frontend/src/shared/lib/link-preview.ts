import { createIsomorphicFn } from "@tanstack/react-start";
import { getRequestHeader } from "@tanstack/react-start/server";
import { getLang, type Lang } from "@/shared/i18n/lang";
import { ru } from "@/shared/i18n/ru";

/**
 * What a person sees when the address is sent in a messenger or a post: title, description, picture.
 * The picture is public/og/baiyz-<lang>.png (1200×630); scripts/check-link-preview.mjs and
 * src/shared/lib/link-preview.test.ts keep the pieces from drifting apart.
 */
export const OG_IMAGE_SIZE = { width: 1200, height: 630 } as const;
export const ogImagePath = (lang: Lang) => `/og/baiyz-${lang}.png`;

const OG_LOCALES: Record<Lang, string> = { ru: "ru_RU", kk: "kk_KZ", en: "en_US" };

/** Where the page lives, as the person who asked sees it: a preview needs absolute addresses. */
export const requestOrigin = createIsomorphicFn()
  .server(() => {
    const host = getRequestHeader("x-forwarded-host") ?? getRequestHeader("host");
    if (!host) return "";
    const local = /^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(host);
    return `${local ? "http" : "https"}://${host}`;
  })
  .client(() => location.origin);

export type PreviewInput = { title: string; description: string; path?: string };

/** The meta tags that make up the preview: Open Graph (Facebook, Telegram, WhatsApp, LinkedIn, Slack) and X. */
export function previewMeta({ title, description, path }: PreviewInput) {
  const lang = getLang();
  const origin = requestOrigin();
  const abs = (p: string) => (origin ? `${origin}${p}` : p);
  const image = abs(ogImagePath(lang));
  return [
    { title },
    { name: "description", content: description },
    { property: "og:type", content: "website" },
    { property: "og:site_name", content: "Baiyz" },
    { property: "og:title", content: title },
    { property: "og:description", content: description },
    ...(path ? [{ property: "og:url", content: abs(path) }] : []),
    { property: "og:locale", content: OG_LOCALES[lang] },
    { property: "og:image", content: image },
    { property: "og:image:type", content: "image/png" },
    { property: "og:image:width", content: String(OG_IMAGE_SIZE.width) },
    { property: "og:image:height", content: String(OG_IMAGE_SIZE.height) },
    { property: "og:image:alt", content: ru.titles.ogAlt },
    { name: "twitter:card", content: "summary_large_image" },
    { name: "twitter:title", content: title },
    { name: "twitter:description", content: description },
    { name: "twitter:image", content: image },
    { name: "twitter:image:alt", content: ru.titles.ogAlt },
  ];
}
