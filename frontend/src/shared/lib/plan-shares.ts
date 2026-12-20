import type { IncomeSource, Obligation } from "@/shared/api/types";
import { inTenge } from "./plan-currency";

export type Share = { key: string; label: string; amount: number; part: number };

const withParts = (rows: Omit<Share, "part">[]): Share[] => {
  const total = rows.reduce((s, r) => s + r.amount, 0);
  return rows
    .filter((r) => r.amount > 0)
    .sort((a, b) => b.amount - a.amount)
    .map((r) => ({ ...r, part: total ? r.amount / total : 0 }));
};

/** What one obligation costs in this month, in tenge. */
export const obligationMonth = (o: Obligation) =>
  o.rule ? (o.rule.amountThisMonth ?? 0) : inTenge(o, o.amount);

const live = (
  month: string,
  o: { rejected?: boolean; endsAt?: string | null; startsAt?: string | null },
) => !o.rejected && (!o.endsAt || o.endsAt >= month) && (!o.startsAt || o.startsAt <= month);

/** The mandatory payments of the month by kind (rent, credit, ...). Proposals nobody confirmed yet are not counted. */
export function obligationShares(
  obligations: Obligation[],
  month: string,
  names: Record<string, string>,
): Share[] {
  const by = new Map<string, number>();
  for (const o of obligations) {
    if (!o.confirmed || !live(month, o)) continue;
    by.set(o.kind, (by.get(o.kind) ?? 0) + obligationMonth(o));
  }
  return withParts([...by].map(([key, amount]) => ({ key, label: names[key] ?? key, amount })));
}

/** The income of the month by source. A month the season switches off counts zero; a varying payout counts its lower bound. */
export function incomeShares(incomes: IncomeSource[], month: string): Share[] {
  const mi = Number(month.slice(5, 7)) - 1;
  return withParts(
    incomes
      .filter((i) => i.confirmed && live(month, i))
      .map((i) => {
        const base = i.amountMin ?? i.amount;
        const k = i.season?.[mi] ?? 1;
        return { key: i.id, label: i.name, amount: inTenge(i, base) * k };
      }),
  );
}
