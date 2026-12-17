import {
  CalendarDays,
  CreditCard,
  GitBranch,
  Globe2,
  Car,
  CircleHelp,
  Ellipsis,
  Home,
  LayoutDashboard,
  PiggyBank,
  Leaf,
  Route,
  Settings2,
  Shuffle,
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
  { id: "quests", name: ru.tabs.quests, icon: Leaf },
  { id: "savings", name: ru.tabs.savings, icon: PiggyBank },
  { id: "profile", name: ru.tabs.profile, icon: Settings2 },
  { id: "faq", name: ru.tabs.faq, icon: CircleHelp },
  // the phone's «Ещё»: everything that has no place in the bottom bar
  { id: "more", name: ru.tabs.more, icon: Ellipsis },
  // reached from a number, not from the menu: /navigator?tab=explain&n=<number>&ref=<object>
  { id: "explain", name: ru.tabs.explain, icon: CircleHelp },
] as const;
export type Tab = (typeof tabs)[number]["id"];
/** Opens a view; `extra` carries its parameters, among them `focus` (the block to land on). */
export type Go = (t: Tab, extra?: Record<string, string | null>) => void;
/** Views that live inside the "Plan" section. */
export const PLAN_VIEWS = ["month", "dates", "payments", "forecast"] as const;
/** The five sections of the sidebar; `tab` is the view a section opens. */
export const SECTIONS = [
  { key: "home", name: ru.tabs.home, tab: "home", icon: LayoutDashboard },
  { key: "plan", name: ru.nav.plan, tab: "month", icon: TrendingUp },
  { key: "transactions", name: ru.tabs.transactions, tab: "transactions", icon: Wallet },
  { key: "goals", name: ru.tabs.goals, tab: "goals", icon: Target },
  { key: "quests", name: ru.tabs.quests, tab: "quests", icon: Route },
] as const;
export const sectionOf = (tab: Tab) =>
  (PLAN_VIEWS as readonly Tab[]).includes(tab) ? "plan" : tab;
/** Screens reached through «Ещё» on a phone: the bar marks «Ещё», and they have the way back to it. */
export const MORE_TABS: Tab[] = ["goals", "quests", "savings", "profile", "faq"];
/** The four places of the phone's bottom bar; the «+» of adding data stands between the second and the third. */
export const PHONE_SECTIONS = [
  ...SECTIONS.filter((s) => ["home", "plan", "transactions"].includes(s.key)),
  { key: "more", name: ru.tabs.more, tab: "more", icon: Ellipsis },
] as const;
export const phoneSectionOf = (tab: Tab) =>
  tab === "more" || MORE_TABS.includes(tab) ? "more" : sectionOf(tab);
export type DatesView = "feed" | "grid";
/** A phone starts with the feed, a wide screen with the grid and the list beside it. */
export const initialDatesView = (): DatesView =>
  typeof window !== "undefined" && window.matchMedia?.("(max-width: 650px)").matches
    ? "feed"
    : "grid";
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
  go: Go;
  change: (a: NavigatorAction) => void;
  pending: boolean;
};
