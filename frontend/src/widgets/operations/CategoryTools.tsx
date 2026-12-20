import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { ViewTabs } from "@/shared/ui/shared";
import { CategoriesPanel } from "@/features/categories";
import { ReviewPanel } from "./ReviewPanel";
import { RulesPanel } from "./RulesPanel";

const t = ru.opsTools;
export type CategoryTab = "review" | "rules" | "list";
export const CATEGORY_TABS: CategoryTab[] = ["review", "rules", "list"];

/** Operations whose category still waits for the person: the number on the «Категории» section and on its first tab. */
export function useReviewCount() {
  const all = useQuery(q.transactions);
  return (all.data ?? []).filter((x) => x.needsReview && !x.voided).length;
}

/**
 * Everything about categories, the second section of «Операции» (?view=categories), with three tabs: operations to
 * check, merchant rules and the register of categories.
 */
export function CategoriesView({
  tab,
  onTab,
  month,
  onAllMonths,
  notify,
}: {
  tab: CategoryTab;
  onTab: (t: CategoryTab) => void;
  /** The month chosen above the sections; it narrows the list to check («all» does not). */
  month: string;
  onAllMonths: () => void;
  notify: (m: string) => void;
}) {
  const waiting = useReviewCount();
  return (
    <section className="nv-block nv-cats" aria-label={t.categoriesTitle}>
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
        {tab === "review" && (
          <ReviewPanel notify={notify} month={month} onAllMonths={onAllMonths} bare />
        )}
        {tab === "rules" && <RulesPanel notify={notify} bare />}
        {tab === "list" && <CategoriesPanel notify={notify} bare />}
      </div>
    </section>
  );
}
