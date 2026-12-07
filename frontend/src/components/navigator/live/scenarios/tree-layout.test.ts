import { describe, expect, it } from "vitest";
import type { TreeNode } from "@/api/types";
import { ancestors, branches, layout } from "./tree-layout";

const n = (path: string[], children: TreeNode[] = []): TreeNode => ({
  move: path.at(-1) ?? null,
  path,
  status: "gap",
  flow: 0,
  gapMonth: 1,
  endCash: 0,
  children,
});
const root = n([], [n(["a"], [n(["a", "b"]), n(["a", "c"])]), n(["b"])]);

describe("decision tree layout", () => {
  it("puts levels in columns and a parent between its children", () => {
    const got = layout(root, new Set(["", "a"]));
    const at = (k: string) => got.nodes.find((p) => p.node.path.join("/") === k)!;
    expect(got.nodes).toHaveLength(5);
    expect(got.links).toHaveLength(4);
    expect(at("a").x).toBeGreaterThan(at("").x);
    expect(at("a").y).toBe((at("a/b").y + at("a/c").y) / 2);
  });
  it("hides a closed branch and knows what to open for a path", () => {
    expect(layout(root, new Set([""])).nodes).toHaveLength(3);
    expect(ancestors(["a", "c"])).toEqual(["", "a"]);
    expect(branches(root)).toEqual(["", "a"]);
  });
});
