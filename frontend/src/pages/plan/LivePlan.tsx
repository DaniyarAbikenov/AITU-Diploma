import { Skel } from "@/shared/ui/Skel";
import { useQuery } from "@tanstack/react-query";
import { useFreshness } from "@/shared/ui/freshness";
import { q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { formatDay, formatMonth, monthRange } from "@/shared/lib/navigator-live";
import { money, moneyIn } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import { PlanMonthScreen, type PlanCheck, type PlanRow } from "@/entities/plan/PlanScreens";
import { MonthEndPanel } from "@/widgets/insights/LiveInsights";
import { incomeStatus } from "@/entities/income/income-status";
import { EverydayPanel, SetAsidePanel } from "@/widgets/money-plan/MoneyPlan";
import type { LiveProps } from "@/shared/model/types";

const known = (n: number | null | undefined, missing = "не задано") =>
  n == null ? missing : money(n);

/** Where a figure of the plan basis came from, in a few words. */
function sourceNote(source: string | undefined, none: string) {
  if (source === "manual" || source === "fallback") return "введено вручную в «Платежах и доходах»";
  if (source === "partial")
    return "не хватает ежедневных нужд, они задаются в «Платежах и доходах»";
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
      name: "Доходы",
      note:
        income?.low != null && income.high != null && income.low !== income.high
          ? `по плану от ${money(income.low)} до ${money(income.high)}`
          : undefined,
      plan: known(income?.value),
      fact: fact(totals.income),
    },
    {
      key: "essential",
      name: "Обязательные",
      note:
        essential?.source === "partial"
          ? "известны только платежи, в расчётах не используются"
          : undefined,
      plan: known(essential?.value),
      fact: "—",
    },
    { key: "spending", name: "Все расходы", plan: "—", fact: fact(totals.expense) },
    ...goals.map((g) => ({
      key: `goal-${g.id}`,
      name: `Взнос: ${g.name}`,
      plan: money(g.monthly),
      fact: g.savedThisMonth ? money(g.savedThisMonth) : "—",
    })),
    ...(oneOff.length
      ? oneOff.map((x) => ({
          key: x.id,
          name: x.name,
          note: `разовая статья, ${formatDate(x.dueOn)}`,
          plan: moneyIn(x.amount, x.currency),
          fact: x.paid ? moneyIn(x.paid, x.currency) : "—",
        }))
      : [{ key: "once", name: "Разовые", plan: "не заданы", fact: "—" }]),
  ];
  const status = p && plan.data ? incomeStatus(plan.data, p, incomes) : null;
  const waiting = status && !status.alert && p!.deficit > 0 ? status.notice : undefined;
  const check: PlanCheck | null = !p
    ? {
        tone: "warn",
        title: "Лимит пока не посчитан",
        text: ru.live.home.noAccounts,
        action: {
          label: ru.live.home.noAccountsAction,
          onClick: () => go("profile", { section: "finance", focus: "accounts" }),
        },
      }
    : {
        tone: p.deficit > 0 && !waiting ? "warn" : "ok",
        title: waiting?.title ?? (p.deficit > 0 ? "Денег не хватает" : "Денег хватает"),
        text:
          waiting?.lines[0] ??
          status?.alert ??
          `${stale ? "Предварительно, до" : "До"} ${formatDate(p.until)}.`,
        action: { label: "Открыть даты", onClick: () => go("dates") },
      };
  const title = formatMonth(month);
  return (
    <PlanMonthScreen
      month={title.charAt(0).toUpperCase() + title.slice(1)}
      figures={[
        {
          label: "Деньги на счетах",
          value: known(plan.data?.liquid, "не посчитано"),
        },
        {
          label: "Доход по плану",
          value: known(income?.value),
          note: sourceNote(income?.source, "нет подтверждённых выплат"),
        },
        {
          label: "Обязательные расходы",
          value: known(essential?.value),
          note: sourceNote(essential?.source, "нет платежей и нужд"),
        },
        {
          // the same figure as the overview: the whole day, needs included
          label: "Лимит трат в день",
          value: known(p?.limitDaily, "не посчитано"),
          note: p ? `до ${formatDay(p.until)}` : "нужен подтверждённый счёт с остатком",
          strong: true,
        },
      ]}
      rows={rows}
      tableNote={
        hasOps
          ? totals.unconverted
            ? ru.fx.unconverted(totals.unconverted)
            : ""
          : "Операций за этот месяц ещё нет, поэтому факт не показан."
      }
      check={check}
      side={
        <>
          <SetAsidePanel go={go} />
          <MonthEndPanel />
          <EverydayPanel go={go} />
        </>
      }
    />
  );
}
