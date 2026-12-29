import { anchorId } from "@/shared/lib/nav-target";
import { useState, type ReactNode } from "react";
import { History, LineChart, Search } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { ViewTabs } from "@/shared/ui/shared";
import { Figures, type Figure } from "@/entities/plan";
import { OpList, type OpRow } from "@/entities/operation";

export type HistoryView = "operations" | "uploads";

/**
 * One operations screen for both modes: the history opens in its own window (own scroll, month switch),
 * so a long list never stretches the page; the page keeps one block (the categories chart) with the button in its header.
 * With `uploads` the history has a second tab: the uploaded statements (each with «Отменить импорт»).
 */
export function OperationsScreen({
  top,
  prompt,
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
  uploads,
  history,
  tools,
}: {
  top?: ReactNode;
  /** An optional question: under the figures and the lists, so its arrival does not push them down. */
  prompt?: ReactNode;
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
  /** Buttons of the block's header, left of the history. */
  tools?: ReactNode;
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
  return (
    <>
      {top}
      <section className="nv-block nv-ops-main" id={anchorId("operations")}>
        <div className="nv-block-head">
          <h2>{ru.designV2.operationsTools}</h2>
          <div className="nv-head-tools">
            {tools}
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
        </div>
      </section>
      <Figures figures={figures} />
      {figuresNote}
      <div className="nv-ops-columns" data-loading={state ? "" : undefined}>
        <section className="nv-block nv-ops-analysis">
          <div className="nv-block-head">
            <h2>{main.title}</h2>
          </div>
          {main.content}
        </section>
        <section className="nv-block nv-ops-recent" aria-label={listTitle}>
          <div className="nv-block-head">
            <h2>{ru.opsHistory.short}</h2>
          </div>
          {open
            ? null
            : (state ??
              (rows.length ? (
                <OpList rows={rows.slice(0, 8)} />
              ) : (
                <p className="nav-small">{empty.text}</p>
              )))}
          {rows.length > 8 && (
            <button
              type="button"
              className="nav-secondary"
              onClick={() => {
                setView("operations");
                setOpen(true);
              }}
            >
              {ru.opsHistory.open} · {ru.opsHistory.count(rows.length)}
            </button>
          )}
        </section>
      </div>
      {prompt}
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
