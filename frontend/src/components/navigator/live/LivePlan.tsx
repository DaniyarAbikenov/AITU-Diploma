import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { formatMonth, monthRange, monthTotals, rateMap } from "@/lib/navigator-live";
import { addDays, enteredAmount, nextMonthly, owedIn } from "@/lib/safe-to-spend";
import { money } from "../model";
import { Panel } from "../shared";
import {
  PlanDatesScreen,
  PlanMonthScreen,
  type DatedEvent,
  type PlanCheck,
  type PlanRow,
} from "../screens/PlanScreens";
import { MonthEndPanel } from "./LiveInsights";
import { incomeStatus } from "./income-status";
import { ObligationsQuick } from "./ObligationChanges";
import { EverydayPanel, SetAsidePanel } from "./MoneyPlan";
import type { LiveProps } from "./types";

const known = (n: number | null | undefined, missing = "не задано") =>
  n == null ? missing : money(n);

export function LivePlanMonth({
  today,
  goals,
  planned,
  incomes,
  obligations,
  go,
  notify,
}: LiveProps) {
  const month = today.slice(0, 7);
  const plan = useQuery(q.moneyPlan),
    basis = useQuery(q.planBasis(month)),
    operations = useQuery(q.transactionsFor(monthRange(month))),
    rates = useQuery(q.rates);
  const failed = [plan, basis, operations].find((x) => x.isError);
  if (failed)
    return (
      <Panel title={ru.common.loadError}>
        <p role="alert">{failed.error?.message}</p>
        <button
          className="nav-secondary"
          onClick={() => [plan, basis, operations].forEach((x) => x.refetch())}
        >
          {ru.common.retry}
        </button>
      </Panel>
    );
  if (plan.isPending || basis.isPending || operations.isPending)
    return (
      <Panel>
        <p className="nav-small">{ru.common.loading}</p>
      </Panel>
    );
  const p = plan.data?.plan ?? null,
    income = basis.data?.income,
    essential = basis.data?.essential;
  const totals = monthTotals(operations.data ?? [], rateMap(rates.data?.rates));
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
          plan: money(x.amount),
          fact: x.paid ? money(x.paid) : "—",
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
        action: { label: ru.live.home.noAccountsAction, onClick: () => go("profile") },
      }
    : {
        tone: p.deficit > 0 && !waiting ? "warn" : "ok",
        title:
          waiting?.title ?? (p.deficit > 0 ? "Есть нехватка денег" : "Дефицита по расчёту нет"),
        text:
          waiting?.lines[0] ??
          status?.alert ??
          `Предварительный расчёт по ${formatDate(p.until)}. Учтены только подтверждённые данные.`,
        action: { label: "Открыть календарь", onClick: () => go("calendar") },
      };
  const title = formatMonth(month);
  return (
    <PlanMonthScreen
      month={title.charAt(0).toUpperCase() + title.slice(1)}
      figures={[
        {
          label: "На текущих счетах и наличными",
          value: known(plan.data?.liquid, "не посчитано"),
        },
        { label: "Доход по плану", value: known(income?.value) },
        { label: "Обязательные расходы", value: known(essential?.value) },
        { label: "Можно тратить в день", value: known(p?.safeDaily, "не посчитано"), strong: true },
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
          <ObligationsQuick obligations={obligations} today={today} notify={notify} />
          <SetAsidePanel go={go} />
          <MonthEndPanel />
          <EverydayPanel go={go} />
        </>
      }
    />
  );
}

/** Days of the list ahead, counting today. */
const AHEAD = 30;

export function LivePlanDates({ today, snap, planned, obligations, incomes, go }: LiveProps) {
  const last = addDays(today, AHEAD - 1);
  type Item = Omit<DatedEvent, "next"> & { order: number; payment: boolean };
  const items: Item[] = [];
  const monthly = (day: number, add: (date: string) => void) => {
    for (let d = nextMonthly(today, day); d <= last; d = nextMonthly(addDays(d, 1), day)) add(d);
  };
  for (const o of snap.confirmedPayments)
    monthly(o.dayOfMonth, (date) => {
      const month = date.slice(0, 7);
      if (!owedIn(o, month)) return;
      const amount = o.rule?.amountsByMonth?.[month] ?? enteredAmount(o, month);
      items.push({
        key: `o${o.id}${date}`,
        date,
        title: o.name,
        note: "обязательный платёж",
        amount: money(-amount),
        order: 0,
        payment: true,
      });
    });
  for (const i of snap.confirmedIncomes)
    monthly(i.dayOfMonth, (date) =>
      items.push({
        key: `i${i.id}${date}`,
        date,
        title: i.name,
        note: `доход${i.amountMin != null ? ", нижняя граница" : ""} · зафиксировано`,
        amount: `+${money(i.amountMin ?? i.amount)}`,
        positive: true,
        order: 1,
        payment: false,
      }),
    );
  for (const x of planned) {
    if (x.status === "cancelled" || x.status === "paid" || x.left <= 0) continue;
    const date = x.dueOn < today ? today : x.dueOn;
    if (date > last) continue;
    const out = x.direction === "expense";
    items.push({
      key: `p${x.id}`,
      date,
      title: x.name,
      note: x.dueOn < today ? "плановая статья, срок прошёл" : "плановая статья",
      amount: out ? money(-x.left) : `+${money(x.left)}`,
      positive: !out,
      order: out ? 0 : 1,
      payment: out,
    });
  }
  items.sort((a, b) => a.date.localeCompare(b.date) || a.order - b.order);
  const next = items.find((x) => x.payment);
  const pending = [...obligations, ...incomes].filter((x) => !x.confirmed && !x.rejected).length;
  return (
    <PlanDatesScreen
      figures={[]}
      events={items.map((x) => ({ ...x, next: x === next }))}
      empty={<p>Подтверждённых событий на {AHEAD} дней вперёд нет.</p>}
      footnote={`Подтверждённые события на ${AHEAD} дней вперёд. Остаток после каждого события в «Моих данных» не считается; прогноз с диапазоном — в «Прогнозе».${pending ? ` Ждут подтверждения: ${pending}, они сюда не входят.` : ""}`}
      extra={
        <div className="nav-actions">
          <button className="nav-secondary" onClick={() => go("calendar")}>
            Открыть календарь
          </button>
          <button className="nav-secondary" onClick={() => go("forecast")}>
            Открыть прогноз
          </button>
        </div>
      }
    />
  );
}
