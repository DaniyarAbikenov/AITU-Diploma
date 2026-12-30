import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it, vi } from "vitest";
import { dictionaries } from "@/shared/i18n/ru";
import { LANGS } from "@/shared/i18n/lang";
import { OG_IMAGE_SIZE, ogImagePath, previewMeta } from "./link-preview";

// outside the start compiler the address comes from the server branch: pretend the request came to baiyz.kz
vi.mock("@tanstack/react-start/server", () => ({
  getRequestHeader: (name: string) => (name === "host" ? "baiyz.kz" : undefined),
}));

// the sources of what a person sees when the address is sent in a messenger; the live page is checked by
// scripts/check-link-preview.mjs in CI
const PUBLIC = path.resolve(__dirname, "../../../public");

describe("link preview", () => {
  for (const lang of LANGS) {
    const titles = dictionaries[lang].titles;

    it(`${lang}: the title and the description of the landing page have a useful length`, () => {
      expect(titles.home.length).toBeGreaterThanOrEqual(40);
      expect(titles.home.length).toBeLessThanOrEqual(60);
      expect(titles.homeText.length).toBeGreaterThanOrEqual(70);
      expect(titles.homeText.length).toBeLessThanOrEqual(200);
      expect(titles.ogAlt.length).toBeGreaterThan(10);
    });

    it(`${lang}: the picture exists, is 1200×630 PNG and small enough for WhatsApp`, () => {
      const file = path.join(PUBLIC, ogImagePath(lang));
      expect(existsSync(file)).toBe(true);
      const buf = readFileSync(file);
      expect(buf.subarray(1, 4).toString()).toBe("PNG");
      expect(buf.readUInt32BE(16)).toBe(OG_IMAGE_SIZE.width);
      expect(buf.readUInt32BE(20)).toBe(OG_IMAGE_SIZE.height);
      expect(statSync(file).size).toBeLessThan(300 * 1024);
    });
  }

  it("the three languages have three different titles", () => {
    expect(new Set(LANGS.map((l) => dictionaries[l].titles.home)).size).toBe(3);
  });

  it("the tags carry title, description, picture and the X card, with absolute addresses", () => {
    const meta = previewMeta({ title: "T", description: "D", path: "/" });
    const get = (k: string) =>
      meta.find((m) => ("property" in m ? m.property : "name" in m ? m.name : "") === k);
    for (const k of [
      "og:title",
      "og:description",
      "og:image",
      "og:url",
      "og:site_name",
      "og:image:width",
      "og:image:height",
      "twitter:card",
      "twitter:image",
    ]) {
      expect(get(k), k).toBeTruthy();
    }
    expect(String((get("og:image") as { content: string }).content)).toMatch(
      /^https?:\/\/.+\/og\/baiyz-ru\.png$/,
    );
    expect((get("twitter:card") as { content: string }).content).toBe("summary_large_image");
  });

  it("the icons and the manifest named in the head exist", () => {
    for (const f of [
      "favicon.ico",
      "favicon-32.png",
      "favicon.svg",
      "apple-touch-icon.png",
      "manifest.webmanifest",
    ]) {
      expect(existsSync(path.join(PUBLIC, f)), f).toBe(true);
    }
  });
});
