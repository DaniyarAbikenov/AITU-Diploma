import {
  CalendarDays,
  CreditCard,
  Globe2,
  Car,
  Home,
  LayoutDashboard,
  Leaf,
  Route,
  Settings2,
  ShieldCheck,
  Target,
  TrendingUp,
  Wallet,
} from "lucide-react";
import type {
  NavGoal,
  NavigatorAction,
  NavigatorState,
  NavTransaction,
  navMetrics,
} from "@/lib/navigator";
import { formatMoney, formatMoneyShort } from "@/lib/format";
import { ru } from "@/i18n/ru";

/** One tenge format for the whole app (src/lib/format.ts): "1 080 000 ₸" and "1,08 млн ₸". */
export const money = (n: number) => formatMoney(n);
export const compact = (n: number) => formatMoneyShort(n);
const dayForms = new Intl.PluralRules("ru-RU");
/** "1 день", "3 дня", "28 дней". */
export const dayCount = (n: number) => {
  const form = dayForms.select(n);
  return `${n} ${form === "one" ? "день" : form === "few" ? "дня" : "дней"}`;
};
/** Money in a given currency (accounts and operations keep their own currency). */
export const moneyIn = (n: number, currency = "KZT") =>
  formatMoney(n, (["KZT", "USD", "EUR", "RUB"].includes(currency) ? currency : "KZT") as "KZT");
export const tabs = [
  { id: "home", name: ru.tabs.home, icon: LayoutDashboard },
  { id: "goals", name: ru.tabs.goals, icon: Target },
  { id: "transactions", name: ru.tabs.transactions, icon: Wallet },
  { id: "month", name: ru.tabs.month, icon: CalendarDays },
  { id: "dates", name: ru.tabs.dates, icon: CalendarDays },
  { id: "payments", name: ru.tabs.payments, icon: Wallet },
  { id: "forecast", name: ru.tabs.forecast, icon: TrendingUp },
  { id: "debts", name: ru.tabs.debts, icon: CreditCard },
  { id: "macro", name: ru.tabs.macro, icon: Globe2 },
  { id: "quests", name: ru.tabs.quests, icon: Leaf },
  { id: "profile", name: ru.tabs.profile, icon: Settings2 },
] as const;
export type Tab = (typeof tabs)[number]["id"];
/** Views that live inside the "Plan" section. */
export const PLAN_MAIN = ["month", "dates", "payments"] as const;
/** Behind "More" inside the plan. */
export const PLAN_MORE = ["forecast", "debts", "macro"] as const;
export const PLAN_VIEWS = [...PLAN_MAIN, ...PLAN_MORE] as const;
/** The five sections of the sidebar; `tab` is the view a section opens. */
export const SECTIONS = [
  { key: "home", name: ru.tabs.home, tab: "home", icon: LayoutDashboard },
  { key: "plan", name: ru.nav.plan, tab: "month", icon: TrendingUp },
  { key: "transactions", name: ru.tabs.transactions, tab: "transactions", icon: Wallet },
  { key: "goals", name: ru.tabs.goals, tab: "goals", icon: Target },
  { key: "quests", name: ru.tabs.quests, tab: "quests", icon: Route },
] as const;
export const PHONE_SECTIONS = SECTIONS.filter((s) =>
  ["home", "plan", "transactions", "quests"].includes(s.key),
);
export const MORE_TABS: Tab[] = ["goals", "profile"];
export const sectionOf = (tab: Tab) =>
  (PLAN_VIEWS as readonly Tab[]).includes(tab) ? "plan" : tab;
/** The view named in ?tab= (old page URLs redirect there; "plan" opens its first view), otherwise the overview. */
export const initialTab = (): Tab => {
  const v =
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("tab");
  if (v === "plan") return PLAN_VIEWS[0];
  // the former "Calendar" section is the grid of "Dates"
  if (v === "calendar") return "dates";
  return tabs.some((t) => t.id === v) ? (v as Tab) : "home";
};
export type DatesView = "feed" | "grid";
/** A phone starts with the feed, a wide screen with the grid and the list beside it; old calendar links ask for the grid. */
export const initialDatesView = (): DatesView => {
  if (typeof window === "undefined") return "grid";
  if (new URLSearchParams(window.location.search).get("tab") === "calendar") return "grid";
  return window.matchMedia?.("(max-width: 650px)").matches ? "feed" : "grid";
};
export type Modal =
  | { type: "transaction"; entry?: NavTransaction }
  | { type: "transfer"; goal: NavGoal }
  | { type: "goal" }
  | { type: "strategy" }
  | { type: "score" }
  | { type: "lesson" }
  | { type: "delete"; entry: NavTransaction }
  | { type: "reset" }
  | null;
export const goalIcon = (kind: NavGoal["kind"]) =>
  kind === "home" ? Home : kind === "car" ? Car : kind === "reserve" ? ShieldCheck : Target;
/** Everything a demo tab needs from the Navigator shell. */
export type DemoTabProps = {
  s: NavigatorState;
  m: ReturnType<typeof navMetrics>;
  open: (m: Modal) => void;
  go: (t: Tab) => void;
  change: (a: NavigatorAction) => void;
  pending: boolean;
};
