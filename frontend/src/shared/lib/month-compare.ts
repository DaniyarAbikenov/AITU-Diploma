/** Spending of a month against the previous one, by category (Operations → comparison of months, DP-38). */
export type CategoryAmount = { categoryId: string; amount: number; prev: number };
export type CategoryChange = CategoryAmount & {
  delta: number;
  /** change in percent of the previous month; null when the previous month had none of it */
  pct: number | null;
};

export type MonthComparison = {
  total: number;
  prevTotal: number;
  delta: number;
  pct: number | null;
  /** categories that changed, the biggest change (up or down) first */
  changes: CategoryChange[];
};

const pctOf = (delta: number, base: number) => (base > 0 ? Math.round((delta / base) * 100) : null);

export function compareMonths(rows: CategoryAmount[]): MonthComparison {
  const total = rows.reduce((s, r) => s + r.amount, 0);
  const prevTotal = rows.reduce((s, r) => s + r.prev, 0);
  const changes = rows
    .map((r) => ({ ...r, delta: r.amount - r.prev, pct: pctOf(r.amount - r.prev, r.prev) }))
    .filter((r) => r.delta !== 0)
    .sort(
      (a, b) => Math.abs(b.delta) - Math.abs(a.delta) || a.categoryId.localeCompare(b.categoryId),
    );
  return {
    total,
    prevTotal,
    delta: total - prevTotal,
    pct: pctOf(total - prevTotal, prevTotal),
    changes,
  };
}
