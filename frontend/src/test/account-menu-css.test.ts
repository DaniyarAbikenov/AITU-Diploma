import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// The account menu carries the class "navigator" (it lives in a portal), and
// ".navigator" sets a full-screen min-height. Without the override below the
// menu stretched to the whole window and spread its items apart.
describe("account menu size", () => {
  const css = readFileSync("src/shared/styles/design-v3.css", "utf8");
  const block = css.match(/\.navigator\.nav-account-menu\s*\{([^}]*)\}/)?.[1] ?? "";

  it("resets the full-screen min-height of .navigator", () => {
    expect(block).toMatch(/min-height:\s*0/);
    expect(block).toMatch(/height:\s*auto/);
  });

  it("never grows taller than the window", () => {
    expect(block).toMatch(/max-height:\s*calc\(100dvh/);
    expect(block).toMatch(/overflow-y:\s*auto/);
  });
});
