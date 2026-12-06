import { useState } from "react";
import { EstimateNote } from "@/components/kit";
import {
  DEMO_DATE,
  NAV_MODEL,
  calendarMonth,
  navMetrics,
  type NavigatorState,
} from "@/lib/navigator";
import { DatesScreen, MonthGrid, type CalendarCell } from "../screens/DatesScreen";
import { EventList, Figures } from "../screens/PlanScreens";
import { compact, initialDatesView, money } from "../model";
import { useUrlDatesView } from "../url-state";
import { december } from "./demo-december";

/** "Dates" of the demo: the same month as a feed or a grid. */
export function DemoDates({
  state: s,
  offset,
  onOffset,
}: {
  state: NavigatorState;
  offset: number;
  onOffset: (n: number) => void;
}) {
  const [view, setView] = useUrlDatesView(initialDatesView);
  const { first, year, month, days, openingBalance, events } = calendarMonth(s, offset);
  const cells: Record<number, CalendarCell[]> = {},
    riskDays: number[] = [];
  let balance = openingBalance;
  for (let day = 1; day <= days; day++) {
    const iso = `${first.slice(0, 8)}${String(day).padStart(2, "0")}`;
    // the balance carried into the day, then after each of its events
    const before = events.filter((e) => e.date < iso).at(-1)?.balance ?? openingBalance;
    const today = events.filter((e) => e.date === iso);
    balance = before;
    if ([balance, ...today.map((e) => e.balance)].some((b) => b < 0)) riskDays.push(day);
    if (today.length)
      cells[day] = today.map((e) => ({
        key: e.id,
        name: e.name,
        amount: `${e.amount > 0 ? "+" : ""}${compact(e.amount)}`,
        positive: e.amount > 0,
      }));
  }
  const risk = openingBalance < 0 || events.some((e) => e.balance < 0);
  const nextPayment = offset === 0 ? events.find((e) => e.amount < 0) : undefined;
  const list = events.map((e) => ({
    key: `${e.id}-${e.date}`,
    date: e.date,
    title: e.name,
    note: `останется ${money(e.balance)}`,
    amount: `${e.amount > 0 ? "+" : ""}${money(e.amount)}`,
    positive: e.amount > 0,
    next: e === nextPayment,
  }));
  const empty = <p>В этом месяце событий нет.</p>;
  const notes = (
    <>
      {!events.some((e) => e.amount < 0) && (
        <p className="nv-hint">Обязательных платежей в расписании за этот период нет.</p>
      )}
      <p className={risk ? "nav-warning" : "nv-hint"}>
        {risk
          ? "При таком плане возникает кассовый разрыв. Проверьте даты платежей и доступный остаток."
          : "По перечисленным событиям отрицательного остатка нет. Повседневные расходы могут изменить результат."}
      </p>
      <p className="nv-hint">
        Диапазон доступного остатка: от расчётного остатка минус {money(s.essential * 0.2)} до
        расчётного остатка; учитывает возможные дополнительные расходы до 20% месячных обязательств.
      </p>
      <EstimateNote asOf={DEMO_DATE} model={NAV_MODEL} />
    </>
  );
  const now = december(s);
  return (
    <DatesScreen
      title={new Date(year, month - 1, 1).toLocaleDateString("ru-RU", {
        month: "long",
        year: "numeric",
      })}
      prev={offset > 0 ? () => onOffset(offset - 1) : undefined}
      next={offset < 11 ? () => onOffset(offset + 1) : undefined}
      view={view}
      onView={setView}
      hint="Демонстрационный план. Каждый месяц рассчитывается отдельно от текущего баланса; повседневные расходы не включены."
      feed={
        <>
          {offset === 0 && (
            <Figures
              figures={[
                {
                  label: "На счёте сейчас",
                  value: money(navMetrics(s).checking),
                  note: "текущий счёт демо",
                },
                {
                  label: "Самый низкий остаток до зарплаты",
                  value: now.lowest ? money(now.lowest.balance) : "платежей нет",
                  note: "после платежей по датам",
                },
                {
                  label: "Остаток в конце месяца",
                  value: money(now.closing),
                  note: "счёт плюс доход минус платежи",
                  strong: true,
                },
              ]}
            />
          )}
          <section className="nv-block nv-feed" aria-label="Лента событий">
            {list.length ? <EventList events={list} /> : empty}
            {notes}
          </section>
        </>
      }
      grid={
        <MonthGrid
          year={year}
          month={month}
          cells={cells}
          riskDays={riskDays}
          events={list}
          empty={empty}
          notes={notes}
        />
      }
    />
  );
}
