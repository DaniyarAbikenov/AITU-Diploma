/** How the overview words a shortage once unconfirmed income is taken into account. Wording only: the limit and the
 * shortage are the server's, and the limit never counts money that is not confirmed. */
import type { IncomeSource, MoneyPlan } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import { addDays, nextMonthly } from "@/shared/lib/safe-to-spend";
import { money } from "@/shared/model/model";

const t = ru.live.home;
type Plan = NonNullable<MoneyPlan["plan"]>;

/** Detected payouts waiting for the user's decision, the nearest first. */
export function pendingIncomes(incomes: IncomeSource[], asOf: string) {
  const next = (i: IncomeSource) => nextMonthly(addDays(asOf, 1), i.dayOfMonth);
  return incomes
    .filter((i) => !i.confirmed && !i.rejected)
    .map((source) => ({ source, date: next(source) }))
    .sort((a, b) => a.date.localeCompare(b.date));
}

export type IncomeStatus = {
  /** Red: short even if the expected money arrives. */
  alert?: string;
  /** Neutral: income is waiting to be confirmed or to arrive. */
  notice?: { title: string; lines: string[] };
  action?: "receive" | "confirm" | "add" | "dates";
};

export function incomeStatus(data: MoneyPlan, p: Plan, incomes: IncomeSource[]): IncomeStatus {
  const e = t.expected;
  const pending = pendingIncomes(incomes, data.asOf);
  const items = data.expected?.items ?? [];
  const left = data.expected?.deficit ?? p.deficit;
  const until = formatDay(p.until);
  const lines = items.map((x) =>
    (x.type === "due" ? e.dueItem : e.item)(x.name, money(x.amount), formatDay(x.date)),
  );
  // money that may already be here comes first; then a payout the user has not decided on
  const action = items.some((x) => x.type === "due")
    ? "receive"
    : pending.length
      ? "confirm"
      : undefined;
  const title = action === "receive" ? e.due : action ? e.unconfirmed : e.notReceived;
  if (p.deficit > 0 && left <= 0)
    return {
      notice: { title, lines: [e.covered(money(p.deficit), until), ...lines] },
      action: action ?? "dates",
    };
  const hasFixed = incomes.some((i) => i.confirmed && !i.rejected);
  const alert =
    p.deficit <= 0
      ? undefined
      : items.length
        ? e.shortAnyway(money(left), until)
        : p.horizon === "income"
          ? e.shortBeforeFixed(money(p.deficit), until, formatDay(addDays(p.until, 1)))
          : (p.mode === "survival" ? t.deficitAll : t.deficit)(money(p.deficit), until);
  if (action)
    return {
      alert,
      notice: {
        title,
        // with a shortage the expected amounts sit under the red line; otherwise say they are not counted yet
        lines: [e.uncounted, ...lines],
      },
      action,
    };
  return { alert, action: alert && !hasFixed && !items.length ? "add" : undefined };
}
