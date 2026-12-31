import { useState, type ReactNode } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { DayButton } from "@/entities/day";
import { localeOf } from "@/shared/i18n/lang";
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
const short = () => new Intl.DateTimeFormat(localeOf(), { month: "short", weekday: "short" });
/** A stop's date as the line's left column: the day, what the day is, and the words that came after «·». */
function stopWhen(s: Stop): { day: string; label: string; note?: string } {
  const [head, ...rest] = s.when.split(" · ");
  const note = [...rest, s.flag].filter(Boolean).join(" · ") || undefined;
  if (s.date && /^\d{4}-\d{2}-\d{2}$/.test(s.date)) {
    const d = new Date(`${s.date}T12:00:00`);
    const parts = short().formatToParts(d);
    const month = parts.find((x) => x.type === "month")?.value.replace(".", "") ?? "";
    const wd = parts.find((x) => x.type === "weekday")?.value ?? "";
    return {
      day: String(Number(s.date.slice(8))),
      label: s.kind === "today" ? ru.designV2.chipsToday : `${month}, ${wd}`,
      note,
    };
  }
  return { day: "", label: head, note };
}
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
  unit = ru.rest.misc.perDay,
  period,
  tiles,
  formula,
  alert,
  message,
  notice,
  note,
  split,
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
  /** The parts of the figure for the bar under it: the needs and the free part. */
  split?: { need: number; free: number };
  stops?: Stop[];
  /** What the "more payments" stop opens when there is no common calculation window. */
  onMore?: () => void;
  summary?: ReactNode;
  calculation?: Calculation;
}) {
  const [how, setHow] = useState(false);
  return (
    <section className="nv-hero nv-limit" aria-labelledby="nv-hero-title">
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
          {split && split.need + split.free > 0 && (
            <div className="nv-split" role="img" aria-label={`${split.need} / ${split.free}`}>
              <i
                className="need"
                style={{ width: `${(split.need / (split.need + split.free)) * 100}%` }}
              />
              <i
                className="free"
                style={{ width: `${(split.free / (split.need + split.free)) * 100}%` }}
              />
            </div>
          )}
          {tiles && <div className="nv-tiles">{tiles}</div>}
          {alert && <p className="nv-hero-alert">{alert}</p>}
          {message && <div className="nv-hero-status">{message}</div>}
          {notice && <div className="nv-hero-status">{notice}</div>}
          {formula && <div className="nv-formula">{formula}</div>}
          {stops.length > 0 && (
            <>
              <h3 className="nv-stops-title" id="nv-stops-title">
                {ru.designV2.stopsTitle}
              </h3>
              <ol className="nv-stops" aria-labelledby="nv-stops-title">
                {stops.map((s) => {
                  const when = stopWhen(s);
                  return (
                    <li key={s.key} className={s.kind}>
                      <div className="when" data-when={s.when + (s.flag ? ` · ${s.flag}` : "")}>
                        <b>{s.date ? <DayButton date={s.date}>{when.day}</DayButton> : when.day}</b>
                        {when.day && when.label ? "\u00a0" : ""}
                        {when.label}
                      </div>
                      <div className="rl" aria-hidden="true">
                        <i />
                      </div>
                      <div className="body">
                        <div className="what-wrap">
                          {s.kind === "more" && (calculation || onMore) ? (
                            <button
                              className="what"
                              onClick={() => (onMore ? onMore() : setHow(true))}
                            >
                              {s.what}
                            </button>
                          ) : (
                            <span className="what">
                              {s.what || ru.designV2.todayName}
                              {s.kind === "salary" && <em>{ru.designV2.payday}</em>}
                            </span>
                          )}
                          {when.note && <small>{when.note}</small>}
                        </div>
                        {s.amount && <strong>{s.amount}</strong>}
                      </div>
                    </li>
                  );
                })}
              </ol>
            </>
          )}
          {note && <div className="nv-hero-note">{note}</div>}
          {(summary || calculation) && (
            <div className="nv-hero-foot">
              {summary && <p>{summary}</p>}
              {calculation && (
                <button className="nv-hero-link" onClick={() => setHow(true)}>
                  {ru.rest.misc.how}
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
