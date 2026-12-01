import { Fragment } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { EstimateNote } from "@/components/kit";
import { DEMO_DATE, NAV_MODEL, calendarMonth, type NavigatorState } from "@/lib/navigator";
import { DayButton } from "../screens/DayButton";
import { Panel } from "../shared";
import { compact, money } from "../model";

export function CalendarTab({
  state: s,
  offset,
  onOffset,
}: {
  state: NavigatorState;
  offset: number;
  onOffset: (n: number) => void;
}) {
  const { first: monthStart, year, month, days, openingBalance, events } = calendarMonth(s, offset);
  const date = new Date(year, month - 1, 1),
    first = (date.getDay() + 6) % 7;
  const rows = Array.from({ length: days }, (_, i) => {
    const day = i + 1,
      iso = `${monthStart.slice(0, 8)}${String(day).padStart(2, "0")}`,
      before = events.filter((e) => e.date <= iso),
      today = events.filter((e) => e.date === iso);
    const balances = [before.at(-1)?.balance ?? openingBalance, ...today.map((e) => e.balance)];
    return { day, iso, events: today, risk: balances.some((b) => b < 0) };
  });
  const hasRisk = events.some((e) => e.balance < 0);
  return (
    <>
      <Panel
        title={date.toLocaleDateString("ru-RU", { month: "long", year: "numeric" })}
        action={
          <div className="nav-actions">
            <button
              aria-label="Предыдущий месяц"
              disabled={offset <= 0}
              onClick={() => onOffset(offset - 1)}
            >
              <ChevronLeft size={20} />
            </button>
            <button
              aria-label="Следующий месяц"
              disabled={offset >= 11}
              onClick={() => onOffset(offset + 1)}
            >
              <ChevronRight size={20} />
            </button>
          </div>
        }
      >
        <p className="nav-small">
          Демонстрационный план. Каждый месяц рассчитывается отдельно от текущего баланса;
          повседневные расходы не включены.
        </p>
        <div className="nav-calendar">
          {["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map((d) => (
            <strong key={d}>{d}</strong>
          ))}
          {Array.from({ length: first }, (_, i) => (
            <span key={`blank${i}`} />
          ))}
          {rows.map((r) => (
            <div
              key={r.day}
              className={`${r.events.length ? "has-event" : ""} ${r.risk ? "risk-day" : ""}`}
            >
              <DayButton date={r.iso}>{r.day}</DayButton>
              {r.events.map((e) => (
                <Fragment key={e.id}>
                  <small>{e.name}</small>
                  <b className={e.amount > 0 ? "nav-positive" : ""}>
                    {e.amount > 0 ? "+" : ""}
                    {compact(e.amount)}
                  </b>
                </Fragment>
              ))}
            </div>
          ))}
        </div>
      </Panel>
      <Panel title="Ближайшие события">
        {events.map((e) => (
          <div key={`${e.id}-${e.date}`} className="nav-event">
            <span className="nav-icon">{Number(e.date.slice(8))}</span>
            <div>
              <strong>{e.name}</strong>
              <p className="nav-small">
                <DayButton date={e.date} /> · остаток после операции: {money(e.balance)}
              </p>
            </div>
            <strong className={e.amount > 0 ? "nav-positive" : ""}>{money(e.amount)}</strong>
          </div>
        ))}
        {!events.some((e) => e.amount < 0) && (
          <p className="nav-small">Обязательных платежей в расписании за этот период нет.</p>
        )}
        <p className={hasRisk || openingBalance < 0 ? "nav-warning" : "nav-small"}>
          {hasRisk || openingBalance < 0
            ? "При таком плане возникает кассовый разрыв. Проверьте даты платежей и доступный остаток."
            : "По перечисленным событиям отрицательного остатка нет. Повседневные расходы могут изменить результат."}
        </p>
        <p className="nav-small">
          Диапазон доступного остатка: от расчётного остатка минус {money(s.essential * 0.2)} до
          расчётного остатка; учитывает возможные дополнительные расходы до 20% месячных
          обязательств.
        </p>
        <EstimateNote asOf={DEMO_DATE} model={NAV_MODEL} />
      </Panel>
    </>
  );
}
