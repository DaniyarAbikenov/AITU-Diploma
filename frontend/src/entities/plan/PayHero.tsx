import { useState, type ReactNode } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { DayButton } from "@/entities/day";
import { ru } from "@/shared/i18n/ru";

export type Stop = {
  key: string;
  kind: "today" | "next" | "payment" | "more" | "info" | "salary";
  when: string;
  /** Set when the stop is one calendar day: its date opens that day. */
  date?: string;
  /** Words that mark the nearest payment: colour alone does not carry it. */
  flag?: string;
  what: string;
  amount?: string;
};
export type Calculation = {
  title: string;
  description: string;
  rows: [label: string, value: string][];
  notes: ReactNode[];
};

/**
 * The answer of the overview: the daily limit, the dated way ahead and the arithmetic behind it.
 * Stops are spaced evenly, so the line shows order, not duration.
 */
export function PayHero({
  title,
  badge,
  action,
  state,
  amount,
  unit = "в день",
  period,
  tiles,
  formula,
  alert,
  message,
  notice,
  note,
  stops = [],
  onMore,
  summary,
  calculation,
}: {
  title: string;
  badge?: ReactNode;
  action?: ReactNode;
  /** Shown instead of the figures: loading, an error or the data that is missing. */
  state?: ReactNode;
  amount?: ReactNode;
  /** What the figure is measured in, next to it. */
  unit?: string;
  period?: ReactNode;
  /** The parts of the figure, each opening its own window. */
  tiles?: ReactNode;
  formula?: ReactNode;
  alert?: string;
  /** What the figure means now, with one next step. */
  message?: ReactNode;
  /** A neutral status with its action, e.g. income waiting to be confirmed. */
  notice?: ReactNode;
  note?: ReactNode;
  stops?: Stop[];
  /** What the "more payments" stop opens when there is no common calculation window. */
  onMore?: () => void;
  summary?: ReactNode;
  calculation?: Calculation;
}) {
  const [how, setHow] = useState(false);
  return (
    <section className="nv-hero" aria-labelledby="nv-hero-title">
      <div className="nv-hero-head">
        <h2 id="nv-hero-title">{title}</h2>
        {badge}
        {action}
      </div>
      {state ? (
        <div className="nv-hero-state">{state}</div>
      ) : (
        <>
          <p className="nv-hero-amount">
            <strong>{amount}</strong> <span>{unit}</span>
          </p>
          <p className="nv-hero-period">{period}</p>
          {tiles && <div className="nv-tiles">{tiles}</div>}
          {formula && <div className="nv-formula">{formula}</div>}
          {alert && <p className="nv-hero-alert">{alert}</p>}
          {message && <div className="nv-hero-status">{message}</div>}
          {notice && <div className="nv-hero-status">{notice}</div>}
          {note && <div className="nv-hero-note">{note}</div>}
          {stops.length > 0 && (
            <>
              <h3 className="nv-stops-title" id="nv-stops-title">
                {ru.designV2.stopsTitle}
              </h3>
              <ol className="nv-stops" aria-labelledby="nv-stops-title">
                {stops.map((s) => (
                  <li key={s.key} className={s.kind}>
                    <span className="when">
                      {s.date ? <DayButton date={s.date}>{s.when}</DayButton> : s.when}
                      {s.flag && <b> · {s.flag}</b>}
                    </span>
                    {s.kind === "more" && (calculation || onMore) ? (
                      <button className="what" onClick={() => (onMore ? onMore() : setHow(true))}>
                        {s.what}
                      </button>
                    ) : (
                      <span className="what">{s.what}</span>
                    )}
                    {s.amount && <strong>{s.amount}</strong>}
                  </li>
                ))}
              </ol>
            </>
          )}
          {(summary || calculation) && (
            <div className="nv-hero-foot">
              {summary && <p>{summary}</p>}
              {calculation && (
                <button className="nv-hero-link" onClick={() => setHow(true)}>
                  Как мы это посчитали?
                </button>
              )}
            </div>
          )}
        </>
      )}
      {calculation && (
        <Dialog open={how} onOpenChange={setHow}>
          <DialogContent className="navigator nav-dialog">
            <DialogHeader>
              <DialogTitle>{calculation.title}</DialogTitle>
              <DialogDescription>{calculation.description}</DialogDescription>
            </DialogHeader>
            <div className="nav-formula">
              {calculation.rows.map(([label, value], i) => (
                <div key={`${label}-${i}`}>
                  <span>{label}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </div>
            {calculation.notes.map((n, i) => (
              <div key={i} className="nav-small">
                {n}
              </div>
            ))}
          </DialogContent>
        </Dialog>
      )}
    </section>
  );
}
