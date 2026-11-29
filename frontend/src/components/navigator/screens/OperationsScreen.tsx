import { useState, type ReactNode } from "react";
import { ChevronDown, Search } from "lucide-react";
import { Figures, type Figure } from "./PlanScreens";
import { OpList, type OpRow } from "./OpList";

/** One operations screen for both modes: a dense list with categories beside it, folded on phones. */
export function OperationsScreen({
  top,
  figures,
  figuresNote,
  listTitle,
  filters,
  search,
  rows,
  state,
  empty,
  aside,
  below,
}: {
  top?: ReactNode;
  figures: Figure[];
  figuresNote?: ReactNode;
  listTitle: string;
  filters: ReactNode;
  search: { label: string; value: string; onChange: (v: string) => void };
  rows: OpRow[];
  /** Loading or an error, shown instead of the list. */
  state?: ReactNode;
  empty: { title: string; text: string };
  aside: { title: string; content: ReactNode };
  below?: ReactNode;
}) {
  const [folded, setFolded] = useState(true);
  return (
    <>
      {top}
      <Figures figures={figures} />
      {figuresNote}
      <div className="nv-columns operations">
        <section className="nv-block">
          <div className="nv-block-head">
            <h2>{listTitle}</h2>
          </div>
          <div className="nav-filters">
            <label className="nav-search">
              <Search size={18} />
              <input
                placeholder={search.label}
                aria-label={search.label}
                value={search.value}
                onChange={(e) => search.onChange(e.target.value)}
              />
            </label>
            {filters}
          </div>
          {state ??
            (rows.length ? (
              <OpList rows={rows} />
            ) : (
              <div className="nav-empty">
                <Search />
                <h3>{empty.title}</h3>
                <p>{empty.text}</p>
              </div>
            ))}
        </section>
        <div className={`nv-aside ${folded ? "folded" : ""}`}>
          <button
            className="nv-aside-toggle"
            aria-expanded={!folded}
            onClick={() => setFolded(!folded)}
          >
            {aside.title}
            <ChevronDown size={18} />
          </button>
          <div className="nv-aside-content">{aside.content}</div>
        </div>
      </div>
      {below}
    </>
  );
}
