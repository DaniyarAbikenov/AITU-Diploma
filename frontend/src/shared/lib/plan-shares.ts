import type { IncomeSource, Obligation } from "@/shared/api/types";
import { inTenge } from "./plan-currency";
import { enteredAmount, owedIn, todayIn } from "./safe-to-spend";

export type Share = { key: string; label: string; amount: number; part: number };

const withParts = (rows: Omit<Share, "part">[]): Share[] => {
  const total = rows.reduce((s, r) => s + r.amount, 0);
  return rows
    .filter((r) => r.amount > 0)
    .sort((a, b) => b.amount - a.amount)
    .map((r) => ({ ...r, part: total ? r.amount / total : 0 }));
};

/** What one obligation costs in a month (default: this one), in tenge: a price changed from a later month and an end are counted. */
export function obligationMonth(o: Obligation, month?: string) {
  if (!month || month === todayIn().slice(0, 7))
    return o.rule ? (o.rule.amountThisMonth ?? 0) : inTenge(o, o.amount);
  if (!owedIn(o, month)) return 0;
  if (o.rule) return o.rule.amountsByMonth?.[month] ?? 0;
  return inTenge(o, enteredAmount(o, month));
}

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
    by.set(o.kind, (by.get(o.kind) ?? 0) + obligationMonth(o, month));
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
        // the server's amount of the month (a season or an end) wins over the plain multiplier
        const seasonal = i.monthly?.[month];
        const factor = seasonal != null && i.amount ? seasonal / i.amount : k;
        return { key: i.id, label: i.name, amount: inTenge(i, base) * factor };
      }),
  );
}

/** The month (YYYY-MM) `n` months after the one `today` (YYYY-MM-DD) is in. */
export const monthAt = (today: string, n: number) => {
  const i = +today.slice(0, 4) * 12 + +today.slice(5, 7) - 1 + n;
  return `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
};
