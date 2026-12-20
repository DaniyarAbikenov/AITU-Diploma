import { readdirSync, readFileSync } from "node:fs";
import { join, normalize, dirname, relative } from "node:path";
import { describe, expect, it } from "vitest";

/** Feature-Sliced Design: a layer imports only itself and the layers below it. */
const LAYERS = ["shared", "entities", "features", "widgets", "pages", "app", "routes"];

/** Imports that still go up. The list only shrinks. */
const KNOWN_UPWARD: string[] = [];

const modules = readdirSync("src", { recursive: true, encoding: "utf8" }).filter((f) =>
  /\.tsx?$/.test(f),
);
const isTest = (f: string) => /\.test\.|^test\//.test(f);
const sources = modules.filter((f) => !isTest(f));
const tests = modules.filter(isTest);

const specifiers = (file: string) =>
  [
    ...readFileSync(join("src", file), "utf8").matchAll(
      /(?:from|import\()\s*"((?:@|\.{1,2})\/[^"]+)"/g,
    ),
  ].map((m) => m[1]);

function upward(file: string) {
  const from = LAYERS.indexOf(file.split("/")[0]);
  if (from < 0) return []; // router, server entry, generated route tree
  return specifiers(file)
    .map((spec) =>
      spec.startsWith("@/") ? spec.slice(2) : relative(".", normalize(join(dirname(file), spec))),
    )
    .filter((target) => LAYERS.indexOf(target.split("/")[0]) > from)
    .map((target) => `${file} -> ${target}`);
}

describe("layers", () => {
  it("imports only downwards", () => {
    expect(sources.flatMap(upward).sort()).toEqual(KNOWN_UPWARD);
  });

  it("enters a slice through its index", () => {
    const deep = /^@\/((?:entities|features|widgets|pages)\/[^/]+)\/.*(?<!\.css)$/;
    const around = [...sources, ...tests].flatMap((file) =>
      specifiers(file)
        .filter((spec) => {
          const slice = deep.exec(spec)?.[1];
          return slice && !file.startsWith(slice + "/");
        })
        .map((spec) => `${file} -> ${spec}`),
    );
    expect(around).toEqual([]);
  });

  it("keeps every module in a layer", () => {
    const roots = new Set(sources.filter((f) => f.includes("/")).map((f) => f.split("/")[0]));
    expect([...roots].filter((r) => !LAYERS.includes(r))).toEqual([]);
  });
});
