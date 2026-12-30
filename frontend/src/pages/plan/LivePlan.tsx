import { Skel } from "@/shared/ui/Skel";
import { useQuery } from "@tanstack/react-query";
import { useFreshness } from "@/shared/ui/freshness";
import { q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { formatDay, formatMonth, monthRange } from "@/shared/lib/navigator-live";
import { money, moneyIn } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import { PlanMonthScreen, type PlanCheck, type PlanRow } from "@/entities/plan";
import { MonthEndPanel } from "@/widgets/insights";
import { incomeStatus } from "@/entities/income";
import { SalarySplitPanel } from "@/features/payday";
import { EverydayPanel } from "@/widgets/money-plan";
import type { LiveProps } from "@/shared/model/types";

const t = ru.planMonth;
const known = (n: number | null | undefined, missing = t.unset) => (n == null ? missing : money(n));

/** Where a figure of the plan basis came from, in a few words. */
function sourceNote(source: string | undefined, none: string) {
  if (source === "manual" || source === "fallback") return t.manual;
  if (source === "partial") return t.noEveryday;
  // counted by the app: nothing to say, the figure explains itself
  return source === "auto" ? undefined : none;
}

export function LivePlanMonth({ today, goals, planned, incomes, obligations, go }: LiveProps) {
  const month = today.slice(0, 7);
  const { stale } = useFreshness();
  const plan = useQuery(q.moneyPlan),
    basis = useQuery(q.planBasis(month)),
    operations = useQuery(q.transactionsFor(monthRange(month))),
    totalsQ = useQuery(q.transactionTotals(monthRange(month)));
  const failed = [plan, basis, operations, totalsQ].find((x) => x.isError);
  if (failed)
    return (
      <Panel title={ru.common.loadError}>
        <p role="alert">{failed.error?.message}</p>
        <button
          className="nav-secondary"
          onClick={() => [plan, basis, operations, totalsQ].forEach((x) => x.refetch())}
        >
          {ru.common.retry}
        </button>
      </Panel>
    );
  if (plan.isPending || basis.isPending || operations.isPending || totalsQ.isPending)
    return (
      <Panel>
        <div
          className="nv-skel-stack"
          aria-busy="true"
          role="status"
          aria-label={ru.common.loading}
        >
          <Skel h={132} />
          <Skel h={72} />
          <Skel h={72} />
          <Skel h={72} />
        </div>
      </Panel>
    );
  const p = plan.data?.plan ?? null,
    income = basis.data?.income,
    essential = basis.data?.essential;
  // income and spending of the month: the server's (services/analytics), the same as the overview
  const totals = totalsQ.data!;
  const hasOps = !!operations.data?.length;
  const fact = (n: number) => (hasOps ? money(n) : "—");
  const oneOff = planned.filter(
    (x) => x.direction === "expense" && x.status !== "cancelled" && x.dueOn.slice(0, 7) === month,
  );
  const rows: PlanRow[] = [
    {
      key: "income",
      name: t.income,
      note:
        income?.low != null && income.high != null && income.low !== income.high
          ? t.incomeRange(money(income.low), money(income.high))
          : undefined,
      plan: known(income?.value),
      fact: fact(totals.income),
    },
    {
      key: "essential",
      name: t.essential,
      note: essential?.source === "partial" ? t.paymentsOnly : undefined,
      plan: known(essential?.value),
      fact: "—",
    },
    { key: "spending", name: t.spending, plan: "—", fact: fact(totals.expense) },
    ...goals.map((g) => ({
      key: `goal-${g.id}`,
      name: t.goal(g.name),
      plan: money(g.monthly),
      fact: g.savedThisMonth ? money(g.savedThisMonth) : "—",
    })),
    ...(oneOff.length
      ? oneOff.map((x) => ({
          key: x.id,
          name: x.name,
          note: t.onceOn(formatDate(x.dueOn)),
          plan: moneyIn(x.amount, x.currency),
          fact: x.paid ? moneyIn(x.paid, x.currency) : "—",
        }))
      : [{ key: "once", name: t.once, plan: t.onceNone, fact: "—" }]),
  ];
  const status = p && plan.data ? incomeStatus(plan.data, p, incomes) : null;
  const waiting = status && !status.alert && p!.deficit > 0 ? status.notice : undefined;
  const check: PlanCheck | null = !p
    ? {
        tone: "warn",
        title: t.noLimit,
        text: ru.live.home.noAccounts,
        action: {
          label: ru.live.home.noAccountsAction,
          onClick: () => go("profile", { section: "finance", focus: "accounts" }),
        },
      }
    : {
        tone: p.deficit > 0 && !waiting ? "warn" : "ok",
        title: waiting?.title ?? (p.deficit > 0 ? t.short : t.enough),
        text: waiting?.lines[0] ?? status?.alert ?? t.until(formatDate(p.until), stale),
        action: { label: t.openDates, onClick: () => go("dates") },
      };
  const title = formatMonth(month);
  return (
    <PlanMonthScreen
      month={title.charAt(0).toUpperCase() + title.slice(1)}
      figures={[
        {
          label: t.onAccounts,
          value: known(plan.data?.liquid, t.notCounted),
        },
        {
          label: t.incomePlan,
          value: known(income?.value),
          note: sourceNote(income?.source, t.noIncome),
        },
        {
          label: t.essentialSpending,
          value: known(essential?.value),
          note: sourceNote(essential?.source, t.noEssential),
        },
        ...(p
          ? [
              {
                label: t.perDay,
                value: money(p.limitDaily),
                note: t.to(formatDate(p.until)),
                strong: true,
              },
            ]
          : []),
      ]}
      rows={rows}
      tableNote={
        hasOps ? (totals.unconverted ? ru.fx.unconverted(totals.unconverted) : "") : t.noFacts
      }
      check={check}
      side={
        <>
          <SalarySplitPanel onNeeds={() => go("payments", { focus: "needs" })} />
          <MonthEndPanel />
          <EverydayPanel go={go} />
        </>
      }
    />
  );
}
