import { localeOf } from "@/shared/i18n/lang";
import { useContext, useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { addDays } from "@/shared/lib/safe-to-spend";
import { OpList, type OpRow } from "@/entities/operation";
import { DayContext, useOpenDay } from "./day-context";

export type DayEvent = {
  key: string;
  title: string;
  note: string;
  amount: string;
  positive?: boolean;
  /** A one-off planned payment that can be cancelled from this row: its id. */
  cancelId?: string;
};

/** Remembers the opened day: every DayButton inside sets it, DayOutlet shows it. */
export function DayProvider({ children }: { children: ReactNode }) {
  const [date, open] = useState<string | null>(null);
  return <DayContext.Provider value={{ date, open }}>{children}</DayContext.Provider>;
}

/** The place of the dialog. Modes differ only in where the data of the day comes from. */
export function DayOutlet({
  children,
}: {
  children: (date: string, close: () => void) => ReactNode;
}) {
  const day = useContext(DayContext);
  return day?.date ? children(day.date, () => day.open(null)) : null;
}

const weekday = (iso: string) =>
  new Date(iso + "T12:00:00Z").toLocaleDateString(localeOf(), { weekday: "long", timeZone: "UTC" });

/** Everything that happened on one day, and what the schedule holds for it. */
export function DayDialog({
  date,
  onClose,
  rows,
  income,
  expense,
  note,
  state,
  events,
  onCancelEvent,
}: {
  date: string;
  onClose: () => void;
  rows: OpRow[];
  /** Totals of the day, already formatted. */
  income: string;
  expense: string;
  note?: ReactNode;
  /** Loading or an error, shown instead of the operations. */
  state?: ReactNode;
  events: DayEvent[];
  onCancelEvent?: (e: DayEvent) => void;
}) {
  const change = useOpenDay();
  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="navigator nav-dialog nv-day-dialog">
        <DialogHeader>
          <DialogTitle>{formatDate(date, true)}</DialogTitle>
          <DialogDescription>
            {weekday(date)} · {ru.rest.day.ops}
          </DialogDescription>
        </DialogHeader>
        <div className="nv-month-nav">
          <button aria-label={ru.rest.day.prev} onClick={() => change?.(addDays(date, -1))}>
            <ChevronLeft size={20} />
          </button>
          <button aria-label={ru.rest.day.next} onClick={() => change?.(addDays(date, 1))}>
            <ChevronRight size={20} />
          </button>
        </div>
        {state ??
          (rows.length ? (
            <>
              <dl className="nv-day-totals">
                <div>
                  <dt>{ru.rest.day.in}</dt>
                  <dd>{income}</dd>
                </div>
                <div>
                  <dt>{ru.rest.day.out}</dt>
                  <dd>{expense}</dd>
                </div>
              </dl>
              <OpList rows={rows} dated={false} />
              {note}
            </>
          ) : (
            <p>{ru.rest.day.none}</p>
          ))}
        {events.length > 0 && (
          <section>
            <h3>{ru.rest.day.schedule}</h3>
            <ul className="nv-ops nv-undated">
              {events.map((e) => (
                <li key={e.key}>
                  <div className="nv-op">
                    <span className="nv-op-name">
                      <strong>{e.title}</strong>
                      <small>{e.note}</small>
                      {onCancelEvent && e.cancelId && (
                        <button
                          type="button"
                          className="nv-row-cancel"
                          onClick={() => onCancelEvent(e)}
                        >
                          {ru.crud.payments.cancel}
                        </button>
                      )}
                    </span>
                    <strong className={`nv-amount ${e.positive ? "positive" : ""}`}>
                      {e.amount}
                    </strong>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}
      </DialogContent>
    </Dialog>
  );
}
