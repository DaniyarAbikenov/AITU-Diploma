/** Working-mode rules on top of /api/v1 data: which money and which events count. Pure and tested. */
import { localeOf } from "@/shared/i18n/lang";
import type {
  Account,
  IncomeSource,
  MoneyPlan,
  Obligation,
  PlannedPayment,
  Rate,
  Transaction,
  TxKind,
} from "@/shared/api/types";

/** Money of the account now in tenge: a foreign-currency account at the latest official rate, never unconverted. */
export const accountKzt = (a: Account): number | null =>
  a.currentBalanceKzt ??
  a.balanceKzt ??
  (a.currency === "KZT" ? (a.currentBalance ?? a.balance) : null);

/** An account counts only when the user confirmed it, chose its type, its balance is known (null ≠ 0) and,
 * for a foreign currency, an official rate exists to convert it. */
export const usableAccount = (a: Account) =>
  !!a.confirmed && !!a.kind && a.balanceKnown !== false && accountKzt(a) !== null;

/** What the working-mode screens share. The money figures are the server's (GET /money-plan → `accounts`,
 * docs/architecture/sources-of-truth.md, step 8): the screens show them and never add up accounts themselves;
 * null while the server has not answered or there is nothing to count. */
export type LiveSnapshot = {
  usable: Account[];
  /** Accounts that still need the user's confirmation, type or balance. */
  needsAttention: Account[];
  /** Spendable money on confirmed current and cash accounts (not those for goals), or null when there is none. */
  liquid: number | null;
  /** Available money on savings accounts, deposits and accounts for goals, or null when there is none. */
  savings: number | null;
  /** Money on accounts marked "for goals": part of `total` and `savings`, never of `liquid`. */
  onGoalAccounts: number;
  total: number | null;
  confirmedPayments: Obligation[];
  confirmedIncomes: IncomeSource[];
  reserveDays: number | null;
  /** Money frozen today (tenge): part of `total`, not of `liquid` / `savings`. */
  frozen: number;
  unlocks: { date: string; amount: number; name: string }[];
  /** Reference only: reserve days if deposits that allow it were withdrawn early. */
  reserveDaysWithEarly: number | null;
};

/** Money on the account now in its own currency: the known balance plus manual operations entered after it. */
export const accountNow = (a: Account) => a.currentBalance ?? a.balance;

/** Frozen part in tenge (0 when nothing is frozen today) and the available rest (BR-11, BR-14). */
export const frozenKzt = (a: Account) => a.frozenKzt ?? 0;
export const availableKzt = (a: Account) => a.availableKzt ?? accountKzt(a);

/** Planned expenses that still need money: not cancelled, not fully paid. */
export const openPlannedExpenses = (planned: PlannedPayment[]) =>
  planned.filter((p) => p.direction === "expense" && p.status !== "cancelled" && p.left > 0);

export function liveSnapshot(input: {
  accounts: Account[];
  obligations: Obligation[];
  incomes: IncomeSource[];
  /** GET /money-plan: the money of the accounts as the server counts it. */
  money?: MoneyPlan | null;
}): LiveSnapshot {
  const usable = input.accounts.filter(usableAccount);
  const unlocks = usable
    .filter((a) => frozenKzt(a) > 0)
    .map((a) => ({ date: a.frozenUntil!, amount: frozenKzt(a), name: a.name }))
    .sort((a, b) => a.date.localeCompare(b.date));
  const acc = input.money?.accounts;
  return {
    usable,
    needsAttention: input.accounts.filter((a) => !usableAccount(a)),
    liquid: input.money?.liquid ?? null,
    savings: acc?.savings ?? null,
    onGoalAccounts: acc?.onGoalAccounts ?? 0,
    total: acc?.total ?? null,
    confirmedPayments: input.obligations.filter((o) => o.confirmed && !o.rejected),
    confirmedIncomes: input.incomes.filter((i) => i.confirmed && !i.rejected),
    reserveDays: acc?.reserveDays ?? null,
    frozen: acc?.frozen ?? 0,
    unlocks,
    reserveDaysWithEarly: acc?.reserveDaysWithEarly ?? null,
  };
}

export const txKind = (t: Transaction): TxKind =>
  t.kind ?? (t.internal ? "transfer_own" : t.amount > 0 ? "income" : "expense");

export const rateMap = (rates: Rate[] | undefined) =>
  Object.fromEntries((rates ?? []).map((r) => [r.currency, r.rate])) as Record<string, number>;

/** Convert between two currencies through tenge. */
export function convert(amount: number, from: string, to: string, rates: Record<string, number>) {
  const f = from === "KZT" ? 1 : rates[from],
    t = to === "KZT" ? 1 : rates[to];
  return f && t ? (amount * f) / t : null;
}

/** First and last day of a YYYY-MM month. */
export function monthRange(month: string) {
  const [y, m] = month.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return { from: `${month}-01`, to: `${month}-${String(last).padStart(2, "0")}` };
}

/** The current month and the `count - 1` months before it, newest first. */
export function recentMonths(today: string, count = 13) {
  let y = +today.slice(0, 4),
    m = +today.slice(5, 7);
  return Array.from({ length: count }, () => {
    const key = `${y}-${String(m).padStart(2, "0")}`;
    m -= 1;
    if (m === 0) {
      m = 12;
      y -= 1;
    }
    return key;
  });
}

export const formatDay = (iso: string) =>
  new Date(iso + "T12:00:00Z").toLocaleDateString(localeOf(), {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });
export const formatMonth = (month: string) =>
  new Date(month + "-15T12:00:00Z").toLocaleDateString(localeOf(), {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
