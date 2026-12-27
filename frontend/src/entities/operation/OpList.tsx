import { formatDate, formatDayShort } from "@/shared/lib/format";
import { ru } from "@/shared/i18n/ru";
import { DayButton } from "@/entities/day";

export type OpRow = {
  id: string;
  date: string;
  title: string;
  sub: string;
  amount: string;
  positive?: boolean;
  onClick?: () => void;
  /** The other leg of a transfer: one click goes to it. */
  pair?: { label: string; onClick: () => void };
  /** Shown as found (the pair that was just opened, an item named in the address). */
  marked?: boolean;
  /** A manual expense: the row offers to remove it without opening it. */
  onCancel?: () => void;
};

/**
 * A dense operation list, newest first. The large date is printed once per day and opens that day;
 * a list of a single day leaves the dates out.
 */
export function OpList({
  rows,
  dated = true,
  dateInSub = false,
}: {
  rows: OpRow[];
  dated?: boolean;
  /** The date as a word after the category (a short list without the date column). */
  dateInSub?: boolean;
}) {
  const sorted = [...rows].sort((a, b) => b.date.localeCompare(a.date));
  return (
    <ul className={`nv-ops ${dated ? "" : "nv-undated"}`}>
      {sorted.map((r, i) => {
        const first = r.date !== sorted[i - 1]?.date;
        const Tag = r.onClick ? "button" : "div";
        return (
          <li
            key={r.id}
            id={`op-${r.id}`}
            className={
              [first ? "first" : "", r.marked ? "nv-marked" : ""].filter(Boolean).join(" ") ||
              undefined
            }
          >
            {dated &&
              (first ? (
                <DayButton date={r.date} className="nv-date">
                  <b>{Number(r.date.slice(8))}</b>
                  <small>{formatDayShort(r.date).split(" ")[1]}</small>
                </DayButton>
              ) : (
                <span className="nv-date" aria-hidden="true" />
              ))}
            <div className="nv-op-cell">
              <Tag className="nv-op" onClick={r.onClick}>
                <span className="nv-op-name">
                  <strong>{r.title}</strong>
                  <small>
                    <span className="sr-only">{formatDate(r.date)}. </span>
                    {r.sub}
                    {dateInSub && ` · ${formatDayShort(r.date)}`}
                  </small>
                </span>
                <strong className={`nv-amount ${r.positive ? "positive" : ""}`}>{r.amount}</strong>
              </Tag>
              {r.onCancel && (
                <button type="button" className="nv-row-cancel" onClick={r.onCancel}>
                  {ru.crud.tx.cancelManual}
                </button>
              )}
              {r.pair && (
                <button type="button" className="nv-op-pair" onClick={r.pair.onClick}>
                  {r.pair.label}
                </button>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
