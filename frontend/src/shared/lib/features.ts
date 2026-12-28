import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import type { FeatureKey, Features } from "@/shared/api/types";
import { SECTIONS, type Tab } from "@/shared/model/model";
import { useSession } from "@/shared/lib/auth";

/** Which switch closes a view; a view without one (profile, questions, «Ещё», a number's page) is always open. */
const TAB_SWITCH: Partial<Record<Tab, FeatureKey>> = {
  home: "section.home",
  month: "section.plan",
  dates: "section.plan",
  payments: "section.plan",
  forecast: "section.plan",
  transactions: "section.transactions",
  goals: "section.goals",
  quests: "section.quests",
  savings: "savings_start",
};

/** What the code gives while the server has said nothing (backend/app/features.py): everything works but these. */
const OFF_BY_DEFAULT: FeatureKey[] = ["spend_strategy", "section.quests", "imports_local"];

export type FeatureView = {
  /** The server has answered, or there is nobody to ask for: the screen may be drawn. */
  ready: boolean;
  on: (key: FeatureKey) => boolean;
  open: (tab: Tab) => boolean;
  /** Where to land when the asked view is closed. */
  first: Tab;
  /** «Обзор» is the same for everybody instead of following the person's situation. */
  staticOverview: boolean;
};

export function featureView(data: Features | undefined, ready: boolean): FeatureView {
  const on = (key: FeatureKey) => data?.on[key] ?? !OFF_BY_DEFAULT.includes(key);
  const open = (tab: Tab) => {
    const key = TAB_SWITCH[tab];
    return !key || on(key);
  };
  return {
    ready,
    on,
    open,
    first: SECTIONS.find((s) => open(s.tab))?.tab ?? "profile",
    staticOverview: data?.overview === "static",
  };
}

/** Everything as the code gives it: the demo is not the site's to switch. */
export const ALL_OPEN = featureView(undefined, true);

/** The switches of /admin → «Функции» for the person who signed in. The server refuses what is closed on its own. */
export function useFeatures(): FeatureView {
  const session = useSession();
  const query = useQuery({ ...q.features, enabled: !!session });
  return featureView(query.data, session === null || query.isSuccess || query.isError);
}
export const useFeature = (key: FeatureKey) => useFeatures().on(key);
