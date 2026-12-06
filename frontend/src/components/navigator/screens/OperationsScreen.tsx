import { useEffect, useState, type ReactNode } from "react";
import { ChevronDown, History, Search } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ru } from "@/i18n/ru";
import { Figures, type Figure } from "./PlanScreens";
import { OpList, type OpRow } from "./OpList";

/**
 * One operations screen for both modes: the history opens in its own window (own scroll, month switch),
 * so a long list never stretches the page; categories sit beside it, folded on phones.
 */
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
  openOnArrival = false,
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
  /** Open the history at once: the address already carries a filter or an operation. */
  openOnArrival?: boolean;
}) {
  const [folded, setFolded] = useState(true);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (openOnArrival) setOpen(true);
  }, [openOnArrival]);
  return (
    <>
      {top}
      <Figures figures={figures} />
      {figuresNote}
      <div className="nv-columns operations">
        <section className="nv-block">
          <div className="nv-block-head">
            <h2>{listTitle}</h2>
            <button className="nav-secondary" onClick={() => setOpen(true)}>
              <History size={16} /> {ru.opsHistory.open}
            </button>
          </div>
          {!state && <p className="nav-small">{ru.opsHistory.count(rows.length)}</p>}
          {state}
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
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="navigator nav-dialog nav-history" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{listTitle}</DialogTitle>
          </DialogHeader>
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
          <div className="nav-history-list">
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
          </div>
        </DialogContent>
      </Dialog>
      {below}
    </>
  );
}
