import type { Tab } from "@/shared/model/model";

/** Views a server address (smart cards, the notification centre) may open. */
const TABS: Tab[] = [
  "home",
  "goals",
  "transactions",
  "dates",
  "payments",
  "forecast",
  "quests",
  "profile",
];

/** The server names the former "Calendar" section: its lists now live in "Payments and incomes". */
export const cardTab = (tab: string): Tab => {
  if (tab === "calendar" || tab === "debts") return "payments";
  if (tab === "macro" || tab === "reserve" || tab === "scenarios" || tab === "tree")
    return "forecast";
  return TABS.includes(tab as Tab) ? (tab as Tab) : "home";
};
