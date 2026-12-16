import { useQuery } from "@tanstack/react-query";
import { useFreshness } from "./freshness";
import { q } from "@/api/client";
import { ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { formatDay, formatMonth, monthRange } from "@/lib/navigator-live";
import { money, moneyIn } from "../model";
import { Panel } from "../shared";
import { PlanMonthScreen, type PlanCheck, type PlanRow } from "../screens/PlanScreens";
import { MonthEndPanel } from "./LiveInsights";
import { incomeStatus } from "./income-status";
import { PaymentsLink } from "./PaymentsLink";
import { EverydayPanel, SetAsidePanel } from "./MoneyPlan";
import type { LiveProps } from "./types";

const known = (n: number | null | undefined, missing = "не задано") =>
  n == null ? missing : money(n);

/** Where a figure of the plan basis came from, in a few words. */
function sourceNote(source: string | undefined, auto: string, none: string) {
  if (source === "manual" || source === "fallback") return "введено вручную в «Платежах и доходах»";
  if (source === "partial")
    return "не хватает ежедневных нужд, они задаются в «Платежах и доходах»";
  return source === "auto" ? auto : none;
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
        <p className="nav-small">{ru.common.loading}</p>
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
        title:
          waiting?.title ?? (p.deficit > 0 ? "Есть нехватка денег" : "Дефицита по расчёту нет"),
        text:
          waiting?.lines[0] ??
          status?.alert ??
          `${stale ? "Предварительный расчёт" : "Расчёт"} по ${formatDate(p.until)}. Учтены только подтверждённые данные.`,
        action: { label: "Открыть даты", onClick: () => go("dates") },
      };
  const title = formatMonth(month);
  return (
    <PlanMonthScreen
      month={title.charAt(0).toUpperCase() + title.slice(1)}
      figures={[
        {
          label: "На текущих счетах, наличными и свободных депозитах",
          value: known(plan.data?.liquid, "не посчитано"),
          note: "остатки подтверждённых счетов",
        },
        {
          label: "Доход по плану",
          value: known(income?.value),
          note: sourceNote(income?.source, "подтверждённые выплаты", "нет подтверждённых выплат"),
        },
        {
          label: "Обязательные расходы",
          value: known(essential?.value),
          note: sourceNote(
            essential?.source,
            "платежи, 1/12 годовых и разовых, ежедневные нужды",
            "нет платежей и нужд",
          ),
        },
        {
          label: "Можно тратить в день",
          value: known(p?.safeDaily, "не посчитано"),
          note: p
            ? `деньги на счетах минус отложенное и платежи, по дням до ${formatDay(p.until)}`
            : "нужен подтверждённый счёт с остатком",
          strong: true,
        },
      ]}
      rows={rows}
      tableNote={
        hasOps
          ? `Факт — по операциям за месяц; переводы между своими счетами не считаются.${totals.unconverted ? ` ${ru.fx.unconverted(totals.unconverted)}` : ""}`
          : "Операций за этот месяц ещё нет, поэтому факт не показан."
      }
      check={check}
      side={
        <>
          <PaymentsLink title={ru.obChange.quickTitle} text={ru.obChange.quickHint} go={go} />
          <SetAsidePanel go={go} />
          <MonthEndPanel />
          <EverydayPanel go={go} />
        </>
      }
    />
  );
}
