import { describe, expect, it } from "vitest";
import type { ScenarioCompare } from "@/api/types";
import { addToTray, compareRows, isWorse } from "./compare";

const run = (b: number, s: number) => ({ base: b, stress: s });
const c = {
  cushionMonths: run(3, 1),
  runwayMonths: { base: null, stress: 4 },
  gapProbability: run(0.1, 0.4),
  limit: run(5000, 2000),
  items: [
    {
      id: "a",
      title: "A",
      params: {},
      effects: [],
      cushionMonths: run(3, 2),
      runwayMonths: { base: null, stress: null },
      gapProbability: run(0.1, 0.2),
      limit: run(5000, 4000),
      missing: [],
    },
  ],
} as unknown as ScenarioCompare;

describe("compare", () => {
  it("takes the base from the combined run and each scenario's own side", () => {
    const rows = compareRows(c);
    expect(rows[0]).toMatchObject({ base: 3, values: [2], together: 1 });
    expect(rows[1]).toMatchObject({ base: null, values: [null], together: 4 });
  });
  it("judges worse by the direction of each row", () => {
    const rows = compareRows(c);
    expect(isWorse(rows[0], 1)).toBe(true);
    expect(isWorse(rows[1], null)).toBe(false);
    expect(isWorse(rows[1], 4)).toBe(true);
    expect(isWorse(rows[2], 0.4)).toBe(true);
    expect(isWorse(rows[3], 6000)).toBe(false);
  });
  it("keeps one entry per scenario", () => {
    const t = addToTray([{ id: "a", title: "A", req: { params: { x: 1 } } }], {
      id: "a",
      title: "A",
      req: { params: { x: 2 } },
    });
    expect(t).toHaveLength(1);
    expect(t[0].req.params.x).toBe(2);
  });
});
