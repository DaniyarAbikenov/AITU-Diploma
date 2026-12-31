import type { ReactNode } from "react";
import { formatDate, formatDayShort } from "@/shared/lib/format";
import { ru } from "@/shared/i18n/ru";
import { DayButton } from "@/entities/day";

export type Figure = {
  label: string;
  value: string;
  /** Where the amount comes from. */
  note?: string;
  strong?: boolean;
};
export type PlanRow = { key: string; name: string; note?: string; plan: string; fact: string };
export type PlanCheck = {
  tone: "ok" | "warn";
  title: string;
  text: string;
  action: { label: string; onClick: () => void };
};
export type DatedEvent = {
  key: string;
  date: string;
  title: string;
  note: string;
  amount: string;
  positive?: boolean;
  /** The nearest payment. */
  next?: boolean;
  /** Already paid or received. */
  dim?: boolean;
  /** Waits for the user's confirmation. */
  pending?: boolean;
  /** Its date has passed with money still owed. */
  overdue?: boolean;
  /** A one-off planned payment that can be cancelled from this row: its id. */
  cancelId?: string;
};

export function Figures({ figures }: { figures: Figure[] }) {
  return (
    <dl className="nv-figures">
      {figures.map((f) => (
        <div key={f.label} className={f.strong ? "strong" : undefined}>
          <dt>{f.label}</dt>
          <dd>{f.value}</dd>
          {f.note && <dd className="nv-figure-note">{f.note}</dd>}
        </div>
      ))}
    </dl>
  );
}

/** "Month": what is planned and what has happened. */
export function PlanMonthScreen({
  month,
  figures,
  rows,
  tableNote,
  check,
  side,
}: {
  month: string;
  figures: Figure[];
  rows: PlanRow[];
  tableNote: string;
  check: PlanCheck | null;
  side?: ReactNode;
}) {
  return (
    <>
      <p className="nv-period">{month}</p>
      <Figures figures={figures} />
      {/* One flow of blocks in two columns: the short table is followed by the cards
          instead of leaving a gap under it while the right column goes on. */}
      <div className="nv-columns nv-flow">
        <section className="nv-block">
          <div className="nv-block-head">
            <h2>{ru.planMonth.title}</h2>
          </div>
          <table className="nv-table">
            <thead>
              <tr>
                <th scope="col">{ru.planMonth.what}</th>
                <th scope="col">{ru.planMonth.plan}</th>
                <th scope="col">{ru.planMonth.fact}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.key}>
                  <th scope="row">
                    {r.name}
                    {r.note && <small>{r.note}</small>}
                  </th>
                  <td>{r.plan}</td>
                  <td>{r.fact}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {tableNote && <p className="nv-hint">{tableNote}</p>}
        </section>
        {check && (
          <section className={`nv-block ${check.tone === "warn" ? "warn" : "check"}`}>
            <h2>{check.title}</h2>
            <p>{check.text}</p>
            <button className="nav-primary" onClick={check.action.onClick}>
              {check.action.label}
            </button>
          </section>
        )}
        {side}
      </div>
    </>
  );
}

export function EventList({
  events,
  onCancel,
}: {
  events: DatedEvent[];
  /** Shows a cancel button on the rows that have a `cancelId`. */
  onCancel?: (e: DatedEvent) => void;
}) {
  return (
    <ol className="nv-dates">
      {events.map((e) => (
        <li
          key={e.key}
          className={
            [e.next && "next", e.dim && "dim", e.pending && "pending", e.overdue && "overdue"]
              .filter(Boolean)
              .join(" ") || undefined
          }
        >
          <DayButton date={e.date} className="nv-date">
            <b>{Number(e.date.slice(8))}</b>
            <small>{formatDayShort(e.date).split(" ")[1]}</small>
          </DayButton>
          <span className="nv-op-name">
            <strong>{e.title}</strong>
            <small>
              <span className="sr-only">{formatDate(e.date)}. </span>
              {e.next ? `${ru.rest.pay.nextPayment} · ` : ""}
              {e.note}
            </small>
            {onCancel && e.cancelId && (
              <button type="button" className="nv-row-cancel" onClick={() => onCancel(e)}>
                {ru.crud.payments.cancel}
              </button>
            )}
          </span>
          <strong className={`nv-amount ${e.positive ? "positive" : ""}`}>{e.amount}</strong>
        </li>
      ))}
    </ol>
  );
}
