import type { Before, ScenarioCompare, ScenarioMetrics, ScenarioRequest } from "@/api/types";

export type TrayItem = { id: string; title: string; req: ScenarioRequest };
export type CompareRow = {
  key: "cushion" | "runway" | "probability" | "limit";
  base: number | null;
  values: (number | null)[];
  together: number | null;
  lowerIsWorse: boolean;
};

const pick = (b: Before<number | null> | undefined, side: "base" | "stress"): number | null =>
  b ? b[side] : null;

/** The rows of the table «base / each scenario / together»: the base is the same for all, taken from the combined run. */
export function compareRows(c: ScenarioCompare): CompareRow[] {
  const of = (
    f: (m: ScenarioMetrics) => Before<number | null> | undefined,
    lowerIsWorse: boolean,
    key: CompareRow["key"],
  ): CompareRow => ({
    key,
    base: pick(f(c), "base"),
    values: c.items.map((i) => pick(f(i), "stress")),
    together: pick(f(c), "stress"),
    lowerIsWorse,
  });
  return [
    of((m) => m.cushionMonths, true, "cushion"),
    of((m) => m.runwayMonths, true, "runway"),
    of((m) => m.gapProbability, false, "probability"),
    of((m) => m.limit, true, "limit"),
  ];
}

/** Is the value worse than the base. A missing runway means «beyond the horizon», the best possible. */
export function isWorse(row: CompareRow, v: number | null): boolean {
  if (row.key === "runway") return v !== null && (row.base === null || v < row.base);
  if (v === null || row.base === null) return false;
  return row.lowerIsWorse ? v < row.base : v > row.base;
}

/** A scenario may be added once; the same id replaces the old entry (new numbers). */
export function addToTray(tray: TrayItem[], item: TrayItem): TrayItem[] {
  return [...tray.filter((x) => x.id !== item.id), item];
}
