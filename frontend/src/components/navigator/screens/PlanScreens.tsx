import type { ReactNode } from "react";
import { formatDate, formatDayShort } from "@/lib/format";
import { DayButton } from "./DayButton";

export type Figure = { label: string; value: string; strong?: boolean };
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
};

export function Figures({ figures }: { figures: Figure[] }) {
  return (
    <dl className="nv-figures">
      {figures.map((f) => (
        <div key={f.label} className={f.strong ? "strong" : undefined}>
          <dt>{f.label}</dt>
          <dd>{f.value}</dd>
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
      <div className="nv-columns">
        <section className="nv-block">
          <div className="nv-block-head">
            <h2>Статьи месяца</h2>
          </div>
          <table className="nv-table">
            <thead>
              <tr>
                <th scope="col">Статья</th>
                <th scope="col">План</th>
                <th scope="col">Факт</th>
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
          <p className="nv-hint">{tableNote}</p>
        </section>
        <div className="nv-stack">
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
      </div>
    </>
  );
}

/** "By date": what happens next and, where it is calculated, what is left after it. */
export function PlanDatesScreen({
  figures,
  events,
  empty,
  footnote,
  extra,
}: {
  figures: Figure[];
  events: DatedEvent[];
  empty: ReactNode;
  footnote: string;
  extra?: ReactNode;
}) {
  return (
    <>
      {figures.length > 0 && <Figures figures={figures} />}
      <section className="nv-block">
        {events.length ? (
          <ol className="nv-dates">
            {events.map((e) => (
              <li key={e.key} className={e.next ? "next" : undefined}>
                <DayButton date={e.date} className="nv-date">
                  <b>{Number(e.date.slice(8))}</b>
                  <small>{formatDayShort(e.date).split(" ")[1]}</small>
                </DayButton>
                <span className="nv-op-name">
                  <strong>{e.title}</strong>
                  <small>
                    <span className="sr-only">{formatDate(e.date)}. </span>
                    {e.next ? "ближайший платёж · " : ""}
                    {e.note}
                  </small>
                </span>
                <strong className={`nv-amount ${e.positive ? "positive" : ""}`}>{e.amount}</strong>
              </li>
            ))}
          </ol>
        ) : (
          empty
        )}
        <p className="nv-hint">{footnote}</p>
      </section>
      {extra}
    </>
  );
}
