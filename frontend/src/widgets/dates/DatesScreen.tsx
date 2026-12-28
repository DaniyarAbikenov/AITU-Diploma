import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { monthlyDate } from "@/shared/lib/safe-to-spend";
import type { DatesView } from "@/shared/model/model";
import { DayButton, useOpenDay } from "@/entities/day";
import { EventList, type DatedEvent } from "@/entities/plan";

export type CalendarCell = {
  key: string;
  name: string;
  amount?: string;
  positive?: boolean;
  dim?: boolean;
};

const VIEWS: [DatesView, string][] = [
  ["feed", "Лента"],
  ["grid", "Сетка"],
];

/** "Dates": when money comes and goes. One month at a time, as a feed or as a calendar. */
export function DatesScreen({
  title,
  prev,
  next,
  view,
  onView,
  hint,
  feed,
  grid,
  below,
}: {
  title: string;
  /** Absent when there is no such month to show. */
  prev?: () => void;
  next?: () => void;
  view: DatesView;
  onView: (v: DatesView) => void;
  hint: string;
  feed: ReactNode;
  grid: ReactNode;
  below?: ReactNode;
}) {
  return (
    <>
      <div className="nv-dates-head nv-month">
        <div className="nv-switch" role="group" aria-label="Вид дат">
          {VIEWS.map(([id, name]) => (
            <button key={id} type="button" aria-pressed={view === id} onClick={() => onView(id)}>
              {name}
            </button>
          ))}
        </div>
        <div className="nv-month-nav">
          <button aria-label="Предыдущий месяц" disabled={!prev} onClick={prev}>
            <ChevronLeft size={20} />
          </button>
          <h2>{title}</h2>
          <button aria-label="Следующий месяц" disabled={!next} onClick={next}>
            <ChevronRight size={20} />
          </button>
        </div>
      </div>
      <p className="nv-hint nv-dates-hint">{hint}</p>
      {view === "feed" ? feed : grid}
      {below}
    </>
  );
}

/** The month as a calendar with the same events as a list beside it (below it on narrow screens). */
export function MonthGrid({
  year,
  month,
  cells,
  riskDays = [],
  pendingDays = [],
  events,
  onCancel,
  empty,
  notes,
}: {
  year: number;
  /** 1–12 */
  month: number;
  cells: Record<number, CalendarCell[]>;
  riskDays?: number[];
  pendingDays?: number[];
  events: DatedEvent[];
  onCancel?: (e: DatedEvent) => void;
  empty: ReactNode;
  notes?: ReactNode;
}) {
  const openDay = useOpenDay();
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const blank = (new Date(Date.UTC(year, month - 1, 1)).getUTCDay() + 6) % 7;
  return (
    <div className="nv-dates-split">
      <section className="nv-block" aria-label="Сетка месяца">
        <div className="nav-calendar">
          {["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map((d) => (
            <strong key={d}>{d}</strong>
          ))}
          {Array.from({ length: blank }, (_, i) => (
            <span key={`blank${i}`} />
          ))}
          {Array.from({ length: days }, (_, i) => {
            const day = i + 1,
              list = cells[day] ?? [];
            return (
              // the whole cell opens the day; the button inside stays the keyboard target
              // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
              <div
                key={day}
                onClick={() => openDay?.(monthlyDate(year, month, day))}
                className={[
                  list.length && "has-event",
                  list.length && list.every((e) => e.dim) && "done-day",
                  riskDays.includes(day) && "risk-day",
                  pendingDays.includes(day) && "pending-event",
                ]
                  .filter(Boolean)
                  .join(" ")}
              >
                <DayButton
                  date={monthlyDate(year, month, day)}
                  label={
                    list.length
                      ? list.map((e) => [e.name, e.amount].filter(Boolean).join(" ")).join(", ")
                      : undefined
                  }
                >
                  {day}
                </DayButton>
                {list.slice(0, 2).map((e) => (
                  <span key={e.key} className={`nv-cell-event${e.dim ? " dim" : ""}`}>
                    <small>{e.name}</small>
                    {e.amount && <b className={e.positive ? "nav-positive" : ""}>{e.amount}</b>}
                  </span>
                ))}
                {list.length > 2 && <small>+{list.length - 2}</small>}
              </div>
            );
          })}
        </div>
      </section>
      <section className="nv-block nv-month-events">
        <div className="nv-block-head">
          <h2>События месяца</h2>
        </div>
        {events.length ? <EventList events={events} onCancel={onCancel} /> : empty}
        {notes}
      </section>
    </div>
  );
}
