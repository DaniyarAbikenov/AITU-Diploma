import { anchorId } from "@/lib/nav-target";
import { useEffect, useState, type ReactNode } from "react";
import { History, Search } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ru } from "@/i18n/ru";
import { ViewTabs } from "../shared";
import { Figures, type Figure } from "./PlanScreens";
import { OpList, type OpRow } from "./OpList";

export type HistoryView = "operations" | "uploads";

/**
 * One operations screen for both modes: the history opens in its own window (own scroll, month switch),
 * so a long list never stretches the page; the page keeps one block (the categories chart) with the button in its header.
 * With `uploads` the history has a second tab: the uploaded statements (each with «Отменить импорт»).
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
  uploads,
  history,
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
  /** The second tab of the history: uploaded statements. */
  uploads?: ReactNode;
  /** The history window held by the caller (another window opens it on a tab); without it the screen keeps it. */
  history?: {
    open: boolean;
    onOpen: (v: boolean) => void;
    view: HistoryView;
    onView: (v: HistoryView) => void;
  };
}) {
  const [ownOpen, setOwnOpen] = useState(false),
    [ownView, setOwnView] = useState<HistoryView>("operations");
  const open = history ? history.open : ownOpen,
    setOpen = history ? history.onOpen : setOwnOpen,
    view = uploads ? (history ? history.view : ownView) : "operations",
    setView = history ? history.onView : setOwnView;
  useEffect(() => {
    if (openOnArrival) setOpen(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- on arrival only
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
            onClick={() => {
              setView("operations");
              setOpen(true);
            }}
          >
            <History size={16} /> <span>{ru.opsHistory.short}</span>
          </button>
        </div>
        {main.content}
      </section>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent
          className="navigator nav-dialog nav-history nv-sheet-full"
          aria-describedby={undefined}
        >
          <DialogHeader>
            <DialogTitle>{view === "uploads" ? ru.opsHistory.uploads : listTitle}</DialogTitle>
          </DialogHeader>
          {uploads && (
            <ViewTabs
              label={ru.opsHistory.views}
              idPrefix="nv-history"
              value={view}
              onChange={setView}
              tabs={[
                { id: "operations", label: ru.opsHistory.operations },
                { id: "uploads", label: ru.opsHistory.uploads },
              ]}
            />
          )}
          {view === "uploads" ? (
            <div className="nav-history-list nv-tab-panel" role="tabpanel" id="nv-history-panel">
              {uploads}
            </div>
          ) : (
            <>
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
            </>
          )}
        </DialogContent>
      </Dialog>
      {below}
    </>
  );
}
