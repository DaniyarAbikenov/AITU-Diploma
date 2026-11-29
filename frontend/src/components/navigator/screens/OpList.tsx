import { formatDate, formatDayShort } from "@/lib/format";

export type OpRow = {
  id: string;
  date: string;
  title: string;
  sub: string;
  amount: string;
  positive?: boolean;
  onClick?: () => void;
};

/** A dense operation list, newest first. The large date is printed once per day. */
export function OpList({ rows }: { rows: OpRow[] }) {
  const sorted = [...rows].sort((a, b) => b.date.localeCompare(a.date));
  return (
    <ul className="nv-ops">
      {sorted.map((r, i) => {
        const first = r.date !== sorted[i - 1]?.date;
        const Tag = r.onClick ? "button" : "div";
        return (
          <li key={r.id} className={first ? "first" : undefined}>
            <Tag className="nv-op" onClick={r.onClick}>
              <span className="nv-date" aria-hidden="true">
                {first && (
                  <>
                    <b>{Number(r.date.slice(8))}</b>
                    <small>{formatDayShort(r.date).split(" ")[1]}</small>
                  </>
                )}
              </span>
              <span className="nv-op-name">
                <strong>{r.title}</strong>
                <small>
                  <span className="sr-only">{formatDate(r.date)}. </span>
                  {r.sub}
                </small>
              </span>
              <strong className={`nv-amount ${r.positive ? "positive" : ""}`}>{r.amount}</strong>
            </Tag>
          </li>
        );
      })}
    </ul>
  );
}
