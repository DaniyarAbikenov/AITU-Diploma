import { EstimateNote } from "@/shared/ui/kit";
import { DEMO_DATE, projectNavigator } from "@/shared/lib/navigator";
import { formatDate } from "@/shared/lib/format";
import { PlanMonthScreen } from "@/entities/plan/PlanScreens";
import { money, type DemoTabProps } from "@/shared/model/model";
import { december } from "./demo-december";

const signed = (n: number) => `${n > 0 ? "+" : ""}${money(n)}`;

export function DemoPlanMonth({ s, go }: Pick<DemoTabProps, "s" | "go">) {
  const d = december(s);
  const forecast = projectNavigator(s, 12).at(-1)!;
  const goals = s.goals.reduce((a, g) => a + g.monthly, 0);
  return (
    <PlanMonthScreen
      month="Декабрь 2026"
      figures={[
        {
          label: `На счёте ${formatDate(DEMO_DATE)}`,
          value: money(d.openingBalance),
          note: "расчётный остаток демо",
        },
        { label: "Доход по расписанию", value: signed(d.earned), note: "выплаты декабря" },
        {
          label: "Платежи по расписанию",
          value: money(-d.paid),
          note: "обязательные платежи декабря",
        },
        {
          label: "Остаток в конце месяца",
          value: money(d.closing),
          note: "счёт плюс доход минус платежи",
          strong: true,
        },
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
              action: { label: "Открыть даты", onClick: () => go("dates") },
            }
          : {
              tone: "ok",
              title: "Разрыва по датам нет",
              text: d.lowest
                ? `Самый низкий остаток до зарплаты — ${money(d.lowest.balance)} после ${formatDate(d.lowest.date)}. Повседневные траты сюда не входят.`
                : "До зарплаты в расписании нет платежей. Повседневные траты сюда не входят.",
              action: { label: "Открыть даты", onClick: () => go("dates") },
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
          <EstimateNote asOf={DEMO_DATE} />
          <button className="nav-secondary" onClick={() => go("forecast")}>
            Открыть прогноз
          </button>
        </section>
      }
    />
  );
}
