import { EstimateNote } from "@/components/kit";
import { DEMO_DATE, NAV_MODEL, calendarMonth, navMetrics, projectNavigator } from "@/lib/navigator";
import { formatDate } from "@/lib/format";
import { PlanDatesScreen, PlanMonthScreen } from "../screens/PlanScreens";
import { money, type DemoTabProps } from "../model";

const signed = (n: number) => `${n > 0 ? "+" : ""}${money(n)}`;

/** December of the demo, taken from the same calendar the "Calendar" section draws. */
function december(s: DemoTabProps["s"]) {
  const { events, openingBalance } = calendarMonth(s, 0);
  const payments = events.filter((e) => e.amount < 0),
    incomes = events.filter((e) => e.amount > 0);
  const salaryAt = events.findIndex((e) => e.amount > 0);
  const beforeSalary = salaryAt < 0 ? events : events.slice(0, salaryAt);
  const lowest = beforeSalary.reduce<(typeof events)[number] | null>(
    (low, e) => (!low || e.balance < low.balance ? e : low),
    null,
  );
  return {
    events,
    payments,
    incomes,
    lowest,
    firstRisk: events.find((e) => e.balance < 0) ?? null,
    paid: -payments.reduce((a, e) => a + e.amount, 0),
    earned: incomes.reduce((a, e) => a + e.amount, 0),
    closing: events.at(-1)?.balance ?? openingBalance,
    openingBalance,
  };
}

export function DemoPlanMonth({ s, go }: Pick<DemoTabProps, "s" | "go">) {
  const d = december(s);
  const forecast = projectNavigator(s, 12).at(-1)!;
  const goals = s.goals.reduce((a, g) => a + g.monthly, 0);
  return (
    <PlanMonthScreen
      month="Декабрь 2026"
      figures={[
        { label: `На счёте ${formatDate(DEMO_DATE)}`, value: money(d.openingBalance) },
        { label: "Доход по календарю", value: signed(d.earned) },
        { label: "Платежи по расписанию", value: money(-d.paid) },
        { label: "Остаток по календарю", value: money(d.closing), strong: true },
      ]}
      rows={[
        {
          key: "mandatory",
          name: "Обязательные",
          note: d.payments.length
            ? d.payments.map((p) => `${p.name} ${Number(p.date.slice(8))}-го`).join(", ")
            : "платежей в расписании нет",
          plan: money(d.paid),
          fact: "—",
        },
        {
          key: "goals",
          name: "Взносы на цели",
          note: "не вычтены из остатка",
          plan: money(goals),
          fact: "—",
        },
        { key: "once", name: "Разовые", note: "в демо не задаются", plan: "не задано", fact: "—" },
        {
          key: "daily",
          name: "Повседневные",
          note: "отдельного плана нет",
          plan: "не задано",
          fact: "—",
        },
      ]}
      tableNote={`Факта за декабрь ещё нет: демо на ${formatDate(DEMO_DATE)}.`}
      check={
        d.firstRisk
          ? {
              tone: "warn",
              title: "Есть разрыв по датам",
              text: `После операции ${formatDate(d.firstRisk.date)} остаток — ${money(d.firstRisk.balance)}. Повседневные траты сюда не входят.`,
              action: { label: "Открыть календарь", onClick: () => go("calendar") },
            }
          : {
              tone: "ok",
              title: "Разрыва по датам нет",
              text: d.lowest
                ? `Самый низкий остаток до зарплаты — ${money(d.lowest.balance)} после ${formatDate(d.lowest.date)}. Повседневные траты сюда не входят.`
                : "До зарплаты в календаре нет платежей. Повседневные траты сюда не входят.",
              action: { label: "Открыть календарь", onClick: () => go("calendar") },
            }
      }
      side={
        <section className="nv-block">
          <h2>Через 12 месяцев</h2>
          <p className="nv-big">{money(forecast.median)}</p>
          <p className="nv-hint">
            Диапазон {money(forecast.low)} – {money(forecast.high)} при расходах ±20%. Это не
            вероятность.
          </p>
          <EstimateNote asOf={DEMO_DATE} model={NAV_MODEL} />
          <button className="nav-secondary" onClick={() => go("forecast")}>
            Открыть прогноз
          </button>
        </section>
      }
    />
  );
}

export function DemoPlanDates({ s }: Pick<DemoTabProps, "s">) {
  const d = december(s);
  const next = d.payments[0];
  return (
    <PlanDatesScreen
      figures={[
        { label: "На счёте сейчас", value: money(navMetrics(s).checking) },
        {
          label: "Самый низкий остаток до зарплаты",
          value: d.lowest ? money(d.lowest.balance) : "платежей нет",
        },
        { label: "Остаток по календарю", value: money(d.closing), strong: true },
      ]}
      events={d.events.map((e) => ({
        key: `${e.id}-${e.date}`,
        date: e.date,
        title: e.name,
        note: `останется ${money(e.balance)}`,
        amount: signed(e.amount),
        positive: e.amount > 0,
        next: e === next,
      }))}
      empty={<p>В календаре на декабрь нет событий.</p>}
      footnote="Декабрь по расписанию демо, от остатка на сегодня. Повседневные траты и взносы на цели в остаток не входят."
    />
  );
}
