import { readCss } from "@/test/read-css";
import { describe, expect, it } from "vitest";

/** Rules of one selector, exactly as written, from every stylesheet of the navigator. */
function rules(selector: string) {
  return ["navigator", "screens", "shell"].flatMap((name) => {
    const css = readCss(`src/shared/styles/${name}.css`).replace(/\/\*[\s\S]*?\*\//g, "");
    return [...css.matchAll(/([^{}@;]+)\{([^{}]*)\}/g)]
      .filter((m) => m[1].split(",").some((s) => s.trim() === selector))
      .map((m) => m[2]);
  });
}

describe("sections have no frame", () => {
  // design v2: a section is a white card (tone, not an outline), so a background is allowed, a border or shadow is not
  it.each([".nav-panel", ".navigator .nv-block"])("%s draws no border or shadow", (sel) => {
    const found = rules(sel);
    expect(found.length).toBeGreaterThan(0);
    for (const body of found) {
      expect(body).not.toMatch(/(^|[;\s])box-shadow\s*:/);
      expect(body).not.toMatch(
        /(^|[;\s])border(-top|-right|-bottom|-left|-width|-style|-color)?\s*:\s*[^0n\s]/,
      );
    }
  });
});

describe("no block is outlined", () => {
  it.each([".navigator .nv-home-side > section", ".navigator .nv-home-cards > section"])(
    "%s has no frame of its own",
    (sel) => {
      expect(rules(sel).join("")).not.toMatch(/(^|[;\s])border\s*:/);
    },
  );
  it.each([
    ".nav-notification",
    ".nav-idea",
    ".nav-way-card",
    ".nav-calendar > div",
    ".navigator .nv-figures",
    ".navigator .nv-block.check",
  ])("%s draws no outline", (sel) => {
    expect(rules(sel).join("")).not.toMatch(/(^|[;\s])border\s*:\s*[1-9]/);
  });
});
