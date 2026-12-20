import { describe, expect, it } from "vitest";
import { compareMonths } from "./month-compare";

describe("compareMonths", () => {
  it("totals both months and orders the changes by size, up or down", () => {
    const c = compareMonths([
      { categoryId: "food", amount: 110_000, prev: 100_000 },
      { categoryId: "cafe", amount: 20_000, prev: 50_000 },
      { categoryId: "health", amount: 5_000, prev: 0 },
      { categoryId: "housing", amount: 150_000, prev: 150_000 },
    ]);
    expect([c.total, c.prevTotal, c.delta, c.pct]).toEqual([285_000, 300_000, -15_000, -5]);
    expect(c.changes.map((r) => [r.categoryId, r.delta, r.pct])).toEqual([
      ["cafe", -30_000, -60],
      ["food", 10_000, 10],
      ["health", 5_000, null],
    ]);
  });

  it("has no percent against an empty month", () => {
    expect(compareMonths([{ categoryId: "food", amount: 1_000, prev: 0 }]).pct).toBeNull();
    expect(compareMonths([]).changes).toEqual([]);
  });
});
