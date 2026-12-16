import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

/** Rules of one selector, exactly as written, from every stylesheet of the navigator. */
function rules(selector: string) {
  return ["navigator", "screens", "shell"].flatMap((name) => {
    const css = readFileSync(`src/components/navigator/${name}.css`, "utf8").replace(
      /\/\*[\s\S]*?\*\//g,
      "",
    );
    return [...css.matchAll(/([^{}@;]+)\{([^{}]*)\}/g)]
      .filter((m) => m[1].split(",").some((s) => s.trim() === selector))
      .map((m) => m[2]);
  });
}

describe("sections have no frame", () => {
  it.each([".nav-panel", ".navigator .nv-block"])("%s draws no border or background", (sel) => {
    const found = rules(sel);
    expect(found.length).toBeGreaterThan(0);
    for (const body of found) expect(body).not.toMatch(/(^|[;\s])(border|background)[a-z-]*\s*:/);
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
