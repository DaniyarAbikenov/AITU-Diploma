import { describe, expect, it } from "vitest";
import { dictionaries, ruDict } from "./ru";
import { kkDict } from "./kk";
import { enDict } from "./en";
import { LANGS, normalizeLang, plural } from "./lang";
import { dataConsentEn, privacyPolicyEn } from "./legal-en";
import { dataConsentKk, privacyPolicyKk } from "./legal-kk";
import { dataConsentOf, privacyPolicyOf } from "./legal";

type Node = Record<string, unknown>;
const isObj = (v: unknown): v is Node => typeof v === "object" && v !== null && !Array.isArray(v);

/** Paths of every leaf of the Russian dictionary that the other dictionary does not carry. */
function missing(base: unknown, other: unknown, path = ""): string[] {
  if (isObj(base)) {
    return Object.keys(base).flatMap((k) =>
      missing(base[k], isObj(other) ? other[k] : undefined, path ? `${path}.${k}` : k),
    );
  }
  return other === undefined ? [path] : [];
}

/** Same in every language on purpose: product and bank names, and the day counter, which is built from `units`. */
const SAME_EVERYWHERE = ["brand.name", "brand.app", "common.days", "banks.ForteBank"];

describe("language codes", () => {
  it("knows exactly ru, kk and en", () => {
    expect([...LANGS].sort()).toEqual(["en", "kk", "ru"]);
  });

  it("normalizes tags from browsers and Telegram", () => {
    expect(normalizeLang("kk-KZ")).toBe("kk");
    expect(normalizeLang("EN-us")).toBe("en");
    expect(normalizeLang("ru")).toBe("ru");
    expect(normalizeLang("de")).toBeNull();
    expect(normalizeLang(undefined)).toBeNull();
  });

  it("plural forms follow Russian rules; kk has one form; en has singular and plural", () => {
    const f = { one: "день", few: "дня", many: "дней" };
    expect(plural(1, f, "ru")).toBe("день");
    expect(plural(3, f, "ru")).toBe("дня");
    expect(plural(11, f, "ru")).toBe("дней");
    expect(plural(5, { one: "day", many: "days" }, "en")).toBe("days");
    expect(plural(1, { one: "day", many: "days" }, "en")).toBe("day");
    expect(plural(5, { one: "күн", many: "күн" }, "kk")).toBe("күн");
  });
});

describe("dictionaries", () => {
  it("kk carries every key of the Russian dictionary", () => {
    expect(missing(ruDict, kkDict).filter((k) => !SAME_EVERYWHERE.includes(k))).toEqual([]);
  });

  it("en carries every key of the Russian dictionary", () => {
    expect(missing(ruDict, enDict).filter((k) => !SAME_EVERYWHERE.includes(k))).toEqual([]);
  });

  it("kk and en are not copies of Russian for the main screens", () => {
    expect(dictionaries.kk.nav).not.toEqual(ruDict.nav);
    expect(dictionaries.en.nav).not.toEqual(ruDict.nav);
    expect(dictionaries.kk.live.home.importAction).not.toBe(ruDict.live.home.importAction);
    expect(dictionaries.en.live.home.importAction).toBe("Import a statement");
  });

  it("keeps function signatures working in every language", () => {
    for (const lang of LANGS) {
      const d = dictionaries[lang];
      expect(typeof d.live.goals.deleteConfirm("X")).toBe("string");
      expect(d.live.goals.deleteConfirm("X")).toContain("X");
      expect(d.imports.removes(5)).toContain("5");
    }
  });

  it("translated strings keep the same placeholders as Russian templates (numbers)", () => {
    for (const lang of ["kk", "en"] as const) {
      expect(dictionaries[lang].nudges.plan.percentHint("4", "")).toContain("4");
      expect(dictionaries[lang].research.done(7)).toContain("7");
    }
  });

  it("reports nothing missing when a dictionary is the Russian one", () => {
    expect(missing(ruDict, ruDict)).toEqual([]);
  });
});

describe("legal texts", () => {
  it("each translation has the sections of the original, in the same shape", () => {
    const shape = (d: { sections: { body: (string | string[])[] }[] }) =>
      d.sections.map((s) => s.body.map((b) => (Array.isArray(b) ? b.length : 0)));
    const ru = { policy: privacyPolicyOf(), consent: dataConsentOf() };
    expect(shape(privacyPolicyKk)).toEqual(shape(ru.policy));
    expect(shape(privacyPolicyEn)).toEqual(shape(ru.policy));
    expect(shape(dataConsentKk)).toEqual(shape(ru.consent));
    expect(shape(dataConsentEn)).toEqual(shape(ru.consent));
  });
});
