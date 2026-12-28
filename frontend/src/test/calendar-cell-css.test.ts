import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync("src/shared/styles/design-v3.css", "utf8");
const cellRules = [...css.matchAll(/[^{}]*\.nav-calendar > div[^{}]*\{[^}]*\}/g)].map((m) => m[0]);

describe("calendar cell states stay inside the cell", () => {
  it("has rules for the cell states", () => {
    expect(cellRules.length).toBeGreaterThan(3);
  });
  it("never scales, casts an outer shadow or draws an outline outside", () => {
    for (const rule of cellRules) {
      expect(rule).not.toMatch(/scale\(/);
      expect(rule).not.toMatch(/outline-offset:\s*[1-9]/);
      expect(rule).not.toMatch(/outline:\s*[1-9]/);
      const shadow = rule.match(/box-shadow:([^;]*);/)?.[1] ?? "";
      if (shadow) expect(shadow).toMatch(/inset/);
    }
  });
  it("clips what the cell holds", () => {
    expect(css).toMatch(/\.nav-calendar > div:has\(\.nv-day\) \{[^}]*overflow: clip/);
  });
});
