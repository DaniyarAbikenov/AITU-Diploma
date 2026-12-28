import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const walk = (dir: string): string[] =>
  readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
const css = walk("src").filter((f) => f.endsWith(".css"));
const code = walk("src").filter((f) => /\.(tsx?|css)$/.test(f));
// set by a library at runtime, not by us
const RUNTIME = new Set(["--radix-popover-trigger-width"]);

describe("every var(--x) without a fallback has a definition", () => {
  it("has no undefined custom properties", () => {
    const defined = new Set<string>();
    for (const f of code)
      for (const m of readFileSync(f, "utf8").matchAll(/(--[\w-]+)["']?\s*:/g)) defined.add(m[1]);
    const missing = new Set<string>();
    for (const f of css) {
      for (const m of readFileSync(f, "utf8").matchAll(/var\(\s*(--[\w-]+)\s*\)/g)) {
        if (!defined.has(m[1]) && !RUNTIME.has(m[1])) missing.add(`${m[1]} (${f})`);
      }
    }
    expect([...missing]).toEqual([]);
  });
});
