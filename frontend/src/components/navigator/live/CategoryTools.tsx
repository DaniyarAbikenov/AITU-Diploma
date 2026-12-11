import { useQuery } from "@tanstack/react-query";
import { Tags } from "lucide-react";
import { q } from "@/api/client";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ru } from "@/i18n/ru";
import { ViewTabs } from "../shared";
import { CategoriesPanel } from "./Categories";
import { ReviewPanel, RulesPanel } from "./LiveDataTools";

const t = ru.opsTools;
export type CategoryTab = "review" | "rules" | "list";
export const CATEGORY_TABS: CategoryTab[] = ["review", "rules", "list"];

/** Operations whose category still waits for the person: the number on the button and on the first tab. */
export function useReviewCount() {
  const all = useQuery(q.transactions);
  return (all.data ?? []).filter((x) => x.needsReview && !x.voided).length;
}

/** The button on the operations screen that opens the categories window. */
export function CategoriesButton({ onOpen }: { onOpen: () => void }) {
  const waiting = useReviewCount();
  return (
    <button
      type="button"
      className="nav-secondary nv-tool-button"
      aria-label={t.categoriesOpen(waiting)}
      onClick={onOpen}
    >
      <Tags size={18} /> <span>{t.categories}</span>
      {waiting > 0 && (
        <span className="nv-tab-badge" aria-hidden="true">
          {waiting}
        </span>
      )}
    </button>
  );
}

/**
 * Everything about categories in one window with three tabs: operations to check, merchant rules and the register
 * of categories. On a phone the window is a full-height sheet (dialog.css), the tabs a sideways-scrolling row.
 */
export function CategoriesDialog({
  open,
  onOpenChange,
  tab,
  onTab,
  notify,
}: {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  tab: CategoryTab;
  onTab: (t: CategoryTab) => void;
  notify: (m: string) => void;
}) {
  const waiting = useReviewCount();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="navigator nav-dialog nv-tools-dialog nv-sheet-full"
        aria-describedby={undefined}
      >
        <DialogHeader>
          <DialogTitle>{t.categoriesTitle}</DialogTitle>
        </DialogHeader>
        <ViewTabs
          label={t.tabsLabel}
          idPrefix="nv-cats"
          value={tab}
          onChange={onTab}
          tabs={[
            { id: "review", label: t.tabs.review, badge: waiting },
            { id: "rules", label: t.tabs.rules },
            { id: "list", label: t.tabs.list },
          ]}
        />
        <div
          className="nv-tab-panel"
          role="tabpanel"
          id="nv-cats-panel"
          aria-labelledby={`nv-cats-tab-${tab}`}
        >
          {tab === "review" && <ReviewPanel notify={notify} bare />}
          {tab === "rules" && <RulesPanel notify={notify} bare />}
          {tab === "list" && <CategoriesPanel notify={notify} bare />}
        </div>
      </DialogContent>
    </Dialog>
  );
}
