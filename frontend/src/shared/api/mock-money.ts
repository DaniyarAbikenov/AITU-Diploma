/** The mock server's own money figures (VITE_API_MODE=mock, tests): what the real server computes in
 * services/analytics.totals and GET /money-plan. Screens never import this file; they read the figures from the API
 * (docs/architecture/sources-of-truth.md, step 8). The rules follow the server's, and the tests next to it check
 * the ones that differed in the old client copy. */
import type {
  Account,
  Goal,
  IncomeSource,
  MoneyPlan,
  Obligation,
  PlannedPayment,
  Transaction,
  TxTotals,
} from "./types";
import { forGoal, goalAccountIds, isLiquid } from "@/shared/lib/goal-accounts";
import {
  accountKzt,
  availableKzt,
  frozenKzt,
  openPlannedExpenses,
  txKind,
  usableAccount,
} from "@/shared/lib/navigator-live";
import { inTenge } from "@/shared/lib/plan-currency";
import {
  amountsFrom,
  owedIn,
  reserveDays,
  safeToSpend,
  type SafeToSpend,
} from "@/shared/lib/safe-to-spend";

const INCOME = new Set(["income", "income_salary", "income_other", "income_interest"]);

/** services/analytics: own moves and cancelled operations are neither income nor spending; the type the user set
 * wins over the sign (an incoming amount typed "expense" is a refund and lowers spending); in tenge at `rates`,
 * without a rate left out and counted in `unconverted`. */
export function mockTotals(rows: Transaction[], rates: Record<string, number> = {}): TxTotals {
  let income = 0,
    expense = 0,
    own = 0,
    unconverted = 0;
  for (const t of rows) {
    if (t.voided) continue;
    const r = t.currency === "KZT" || !t.currency ? 1 : rates[t.currency];
    const k = txKind(t);
    if (k === "transfer_own") {
      if (r && t.amount < 0) own += -t.amount * r;
      continue;
    }
    if (!r) {
      unconverted += 1;
      continue;
    }
    const v = t.amount * r;
    const isIncome = t.kind ? INCOME.has(t.kind) : v > 0;
    if (isIncome) income += v;
    else expense += -v;
  }
  return {
    income: Math.round(income),
    expense: Math.round(expense),
    own: Math.round(own),
    unconverted,
  };
}

const sumAvailable = (xs: Account[]) =>
  xs.length ? xs.reduce((a, x) => a + (availableKzt(x) ?? 0), 0) : null;

/** GET /money-plan: `liquid`, `accounts` and the limit, as the server counts them. */
export function mockMoney(input: {
  today: string;
  essentialExpenses: number | null | undefined;
  accounts: Account[];
  obligations: Obligation[];
  incomes: IncomeSource[];
  planned?: PlannedPayment[];
  /** the goals: a savings or deposit account linked to one is money for it, out of the daily limit */
  goals?: Pick<Goal, "accountId">[];
}): {
  liquid: number | null;
  liquidAccounts: MoneyPlan["liquidAccounts"];
  accounts: MoneyPlan["accounts"];
  sts: SafeToSpend | null;
} {
  const usable = input.accounts.filter(usableAccount);
  const linked = goalAccountIds(input.goals ?? []);
  const liquid = sumAvailable(usable.filter((a) => isLiquid(a, linked)));
  const savings = sumAvailable(usable.filter((a) => a.kind === "savings" || a.kind === "deposit"));
  const frozen = usable.reduce((a, x) => a + frozenKzt(x), 0);
  const early = usable
    .filter((a) => a.earlyWithdrawal === "yes" || a.earlyWithdrawal === "lose_interest")
    .reduce((a, x) => a + frozenKzt(x), 0);
  const payments = input.obligations.filter((o) => o.confirmed && !o.rejected);
  const sts =
    liquid === null
      ? null
      : safeToSpend({
          today: input.today,
          balance: liquid,
          incomeDays: input.incomes
            .filter((i) => i.confirmed && !i.rejected)
            .map((i) => i.dayOfMonth),
          payments: payments.map((o) => ({
            dayOfMonth: o.dayOfMonth,
            amount: inTenge(o, o.amount),
            name: o.name,
            endsAt: o.endsAt,
            amountsByMonth: {
              ...Object.fromEntries(
                Object.entries(amountsFrom(o, input.today.slice(0, 7))).map(([month, v]) => [
                  month,
                  inTenge(o, v),
                ]),
              ),
              ...Object.fromEntries(
                Object.entries(o.rule?.amountsByMonth ?? {}).filter(
                  ([month, v]) => v != null && owedIn(o, month),
                ),
              ),
              ...o.leftByMonth,
            },
          })),
          oneOff: openPlannedExpenses(input.planned ?? []).map((p) => ({
            date: p.dueOn,
            amount: inTenge(p, p.left),
            name: p.name,
          })),
        });
  // the reserve policy of the server is three months (services/money_plan.targets)
  const essential = input.essentialExpenses ?? null;
  const goal = essential && essential > 0 ? essential * 3 : null;
  return {
    liquid,
    liquidAccounts: usable
      .filter((a) => isLiquid(a, linked))
      .map((a) => ({
        id: a.id,
        bank: a.bank,
        name: a.name,
        kind: a.kind ?? null,
        currency: a.currency ?? "KZT",
        amount: a.availableBalance ?? a.currentBalance ?? a.balance,
        amountKzt: availableKzt(a) ?? 0,
      })),
    sts,
    accounts: {
      reserve: {
        days: savings === null ? null : reserveDays(savings, essential),
        savings,
        essentialMonth: essential,
        targetDays: 90,
        missingToTarget: savings === null || goal === null ? null : Math.max(0, goal - savings),
      },
      savings,
      total: usable.length ? usable.reduce((a, x) => a + (accountKzt(x) ?? 0), 0) : null,
      onGoalAccounts: usable
        .filter((a) => forGoal(a, linked))
        .reduce((s, a) => s + (accountKzt(a) ?? 0), 0),
      frozen,
      reserveDays: savings === null ? null : reserveDays(savings, input.essentialExpenses),
      reserveDaysWithEarly:
        early > 0 ? reserveDays((savings ?? 0) + early, input.essentialExpenses) : null,
    },
  };
}
