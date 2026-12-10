import { anchorId } from "@/lib/nav-target";
import { useEffect, useState, type ReactNode } from "react";
import { History, Search } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ru } from "@/i18n/ru";
import { Figures, type Figure } from "./PlanScreens";
import { OpList, type OpRow } from "./OpList";

/**
 * One operations screen for both modes: the history opens in its own window (own scroll, month switch),
 * so a long list never stretches the page; the page keeps one block (the categories chart) with the button in its header.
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
  main,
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
  /** The block on the page: a chart or figures; the history button sits in its header. */
  main: { title: string; content: ReactNode };
  below?: ReactNode;
  /** Open the history at once: the address already carries a filter or an operation. */
  openOnArrival?: boolean;
}) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (openOnArrival) setOpen(true);
  }, [openOnArrival]);
  return (
    <>
      {top}
      <Figures figures={figures} />
      {figuresNote}
      <section className="nv-block nv-ops-main" id={anchorId("operations")}>
        <div className="nv-block-head">
          <h2>{main.title}</h2>
          <button
            className="nav-secondary nv-history-button"
            aria-label={ru.opsHistory.open}
            title={`${ru.opsHistory.open} · ${ru.opsHistory.count(rows.length)}`}
            onClick={() => setOpen(true)}
          >
            <History size={16} /> <span>{ru.opsHistory.short}</span>
          </button>
        </div>
        {main.content}
      </section>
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
