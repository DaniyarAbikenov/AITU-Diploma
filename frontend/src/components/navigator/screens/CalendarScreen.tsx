import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { monthlyDate } from "@/lib/safe-to-spend";
import { DayButton } from "./DayButton";
import { EventList, type DatedEvent } from "./PlanScreens";

export type CalendarCell = { key: string; name: string; amount?: string; positive?: boolean };

/** A month grid on wide screens and the same month as a list, which is all a phone shows. */
export function CalendarScreen({
  title,
  prev,
  next,
  gridNote,
  year,
  month,
  cells,
  riskDays = [],
  pendingDays = [],
  events,
  empty,
  notes,
  below,
}: {
  title: string;
  /** Absent when there is no such month to show. */
  prev?: () => void;
  next?: () => void;
  gridNote: string;
  year: number;
  /** 1–12 */
  month: number;
  cells: Record<number, CalendarCell[]>;
  riskDays?: number[];
  pendingDays?: number[];
  events: DatedEvent[];
  empty: ReactNode;
  notes?: ReactNode;
  below?: ReactNode;
}) {
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const blank = (new Date(Date.UTC(year, month - 1, 1)).getUTCDay() + 6) % 7;
  return (
    <>
      <section className="nv-block nv-month">
        <div className="nv-block-head">
          <h2>{title}</h2>
          <div className="nv-month-nav">
            <button aria-label="Предыдущий месяц" disabled={!prev} onClick={prev}>
              <ChevronLeft size={20} />
            </button>
            <button aria-label="Следующий месяц" disabled={!next} onClick={next}>
              <ChevronRight size={20} />
            </button>
          </div>
        </div>
        <p className="nv-hint">{gridNote}</p>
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
              <div
                key={day}
                className={[
                  list.length && "has-event",
                  riskDays.includes(day) && "risk-day",
                  pendingDays.includes(day) && "pending-event",
                ]
                  .filter(Boolean)
                  .join(" ")}
              >
                <DayButton date={monthlyDate(year, month, day)}>{day}</DayButton>
                {list.slice(0, 2).map((e) => (
                  <span key={e.key} className="nv-cell-event">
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
        {events.length ? <EventList events={events} /> : empty}
        {notes}
      </section>
      {below}
    </>
  );
}
