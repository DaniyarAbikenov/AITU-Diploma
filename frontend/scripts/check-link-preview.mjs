// What a person sees when the address is sent in a messenger: title, description, picture, favicon, in every language.
// Reads the page like a messenger's robot does (no scripts, only the HTML) and fails when something is missing.
//   node scripts/check-link-preview.mjs http://127.0.0.1:8080       (CI, through the gateway of the test stack)
//   node scripts/check-link-preview.mjs https://baiyz.kz            (the real address, by hand)
// Run by the "Compose smoke test" job of .github/workflows/ci-cd.yml; the same rules for the sources: src/shared/lib/link-preview.test.ts.

const base = (process.argv[2] ?? "http://127.0.0.1:8080").replace(/\/$/, "");
const LANGS = ["ru", "kk", "en"];
const problems = [];
const fail = (lang, msg) => problems.push(`[${lang}] ${msg}`);

const decode = (s) =>
  s
    .replace(/&quot;/g, '"')
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");

function metaOf(html) {
  const meta = {};
  for (const tag of html.match(/<meta\s[^>]*>/g) ?? []) {
    const key = /(?:property|name)="([^"]+)"/.exec(tag)?.[1];
    const content = /content="([^"]*)"/.exec(tag)?.[1];
    if (key && content !== undefined) meta[key] ??= decode(content);
  }
  return meta;
}

const linkHrefs = (html, rel) =>
  [...html.matchAll(/<link\s[^>]*>/g)]
    .map((m) => m[0])
    .filter((t) => new RegExp(`rel="${rel}"`).test(t))
    .map((t) => decode(/href="([^"]*)"/.exec(t)?.[1] ?? ""));

function pngSize(buf) {
  const sig = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  if (buf.length < 24 || !buf.subarray(0, 8).equals(sig)) return null;
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

const get = async (url, headers = {}) => fetch(url, { headers, redirect: "follow" });

const titles = {};
for (const lang of LANGS) {
  const res = await get(`${base}/`, { cookie: `nav_lang=${lang}`, accept: "text/html" });
  if (!res.ok) {
    fail(lang, `the page answered ${res.status}`);
    continue;
  }
  const html = await res.text();
  const title = decode(/<title[^>]*>([^<]*)<\/title>/.exec(html)?.[1] ?? "");
  const m = metaOf(html);
  titles[lang] = title;

  if (title.length < 40 || title.length > 60)
    fail(lang, `title is ${title.length} characters, want 40–60: "${title}"`);
  const desc = m.description ?? "";
  if (desc.length < 70 || desc.length > 200)
    fail(lang, `description is ${desc.length} characters, want 70–200`);
  for (const k of [
    "og:title",
    "og:description",
    "og:image",
    "og:url",
    "og:type",
    "og:site_name",
    "og:locale",
    "og:image:width",
    "og:image:height",
    "og:image:alt",
    "twitter:card",
    "twitter:title",
    "twitter:description",
    "twitter:image",
  ]) {
    if (!m[k]) fail(lang, `${k} is missing`);
  }
  if (m["og:title"] && m["og:title"] !== title) fail(lang, "og:title differs from <title>");
  if (m["twitter:card"] && m["twitter:card"] !== "summary_large_image")
    fail(lang, "twitter:card is not summary_large_image");

  for (const key of ["og:image", "twitter:image"]) {
    const src = m[key];
    if (!src) continue;
    if (!/^https?:\/\//.test(src)) {
      fail(lang, `${key} is not an absolute address: ${src}`);
      continue;
    }
    // the address in the tag names the public host; the check reads the file from the address it was given
    const img = await get(`${base}${new URL(src).pathname}`);
    const type = img.headers.get("content-type") ?? "";
    const buf = Buffer.from(await img.arrayBuffer());
    const size = pngSize(buf);
    if (!img.ok) fail(lang, `${key} answered ${img.status}`);
    else if (!type.startsWith("image/png")) fail(lang, `${key} is ${type}, want image/png`);
    else if (!size || size.width !== 1200 || size.height !== 630)
      fail(lang, `${key} is ${size ? `${size.width}×${size.height}` : "not a PNG"}, want 1200×630`);
    else if (buf.length > 300 * 1024)
      fail(
        lang,
        `${key} is ${Math.round(buf.length / 1024)} KB, WhatsApp skips pictures over 300 KB`,
      );
  }

  if (lang === "ru") {
    const files = [
      ...linkHrefs(html, "icon"),
      ...linkHrefs(html, "apple-touch-icon"),
      ...linkHrefs(html, "manifest"),
    ];
    if (files.length < 4) fail(lang, "icon, apple-touch-icon or manifest links are missing");
    for (const href of files) {
      const r = await get(new URL(href, `${base}/`).toString());
      if (!r.ok) fail(lang, `${href} answered ${r.status}`);
    }
  }
}
if (new Set(Object.values(titles)).size !== Object.keys(titles).length) {
  problems.push("the title is the same in two languages: the cookie nav_lang is not applied");
}

if (problems.length) {
  console.error(
    `Link preview of ${base}: ${problems.length} problem(s)\n- ${problems.join("\n- ")}`,
  );
  process.exit(1);
}
console.log(
  `Link preview of ${base}: title, description, picture and icons are in place in ${LANGS.join(", ")}`,
);
