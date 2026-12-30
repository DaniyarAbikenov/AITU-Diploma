import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { describe, expect, it, vi } from "vitest";
import { LANGS } from "@/shared/i18n/lang";
import { INDEXED_PATHS, langPath, searchLinks } from "./seo";

vi.mock("@tanstack/react-start/server", () => ({
  getRequestHeader: (name: string) => (name === "host" ? "baiyz.kz" : undefined),
}));

const FRONTEND = path.resolve(__dirname, "../../..");
const ORIGIN = "https://baiyz.kz";

describe("search engines", () => {
  it("the sitemap lists every open page in every language and nothing else", () => {
    const xml = readFileSync(path.join(FRONTEND, "public/sitemap.xml"), "utf8");
    const listed = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
    const open = INDEXED_PATHS.flatMap((p) => LANGS.map((l) => ORIGIN + langPath(p, l)));
    expect(listed.sort()).toEqual(open.sort());
  });

  it("robots.txt names the sitemap", () => {
    const robots = readFileSync(path.join(FRONTEND, "public/robots.txt"), "utf8");
    expect(robots).toContain(`Sitemap: ${ORIGIN}/sitemap.xml`);
  });

  it("a page has one canonical address and all its languages", () => {
    const links = searchLinks("/privacy");
    expect(links.filter((l) => l.rel === "canonical")).toHaveLength(1);
    expect(links.flatMap((l) => ("hrefLang" in l ? [l.hrefLang] : []))).toEqual([
      ...LANGS,
      "x-default",
    ]);
  });

  it("every other page with a screen is closed to search", () => {
    const dir = path.join(FRONTEND, "src/routes");
    for (const file of readdirSync(dir)) {
      if (!file.endsWith(".tsx") || file.startsWith("__")) continue;
      const src = readFileSync(path.join(dir, file), "utf8");
      if (!src.includes("component:")) continue; // an old address that only redirects
      const open = src.includes("searchLinks(");
      const closed = /NOINDEX|content: "noindex"/.test(src);
      expect(open !== closed, file).toBe(true);
    }
  });
});
