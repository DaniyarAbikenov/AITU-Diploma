/**
 * Words of the notification centre. The server (services/notifications.py) sends facts only: what is due, how much,
 * in how many days, what a statement brought; this file turns them into a title, a line and the button's label.
 */
import type { AppNotification } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatMoney } from "./format";

const t = ru.notifications;

export interface NotificationWords {
  title: string;
  text: string;
  action: string;
}

const forms = new Intl.PluralRules("ru-RU");
const count = (n: number, one: string, few: string, many: string) => {
  const f = forms.select(n);
  return `${n} ${f === "one" ? one : f === "few" ? few : many}`;
};
const days = (n: number) => count(n, "день", "дня", "дней");
const operations = (n: number) => count(n, "операция", "операции", "операций");

/** «12 декабря» from YYYY-MM-DD, the same for every time zone. */
export const dayWords = (iso: string) =>
  new Date(iso + "T12:00:00Z").toLocaleDateString("ru-RU", {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  });

const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const str = (v: unknown) => (typeof v === "string" ? v : "");

export function notificationWords(n: AppNotification): NotificationWords {
  const f = n.facts;
  switch (n.kind) {
    case "payment_due":
    case "planned_due": {
      const d = num(f.days),
        name = str(f.name);
      return {
        title: d <= 0 ? t.dueToday(name) : d === 1 ? t.dueTomorrow(name) : t.dueIn(days(d), name),
        text: t.dueText(formatMoney(num(f.amount)), dayWords(n.date)),
        action: t.openPayment,
      };
    }
    case "payment_late":
      return {
        title: t.late(str(f.name)),
        text: t.lateText(formatMoney(num(f.amount)), dayWords(n.date)),
        action: t.openPayment,
      };
    case "review":
      return {
        title: t.review(operations(num(f.count)), forms.select(num(f.count)) === "one"),
        text: t.reviewText,
        action: t.reviewAction,
      };
    case "import": {
      const bank = str(f.bank);
      if (f.failed)
        return { title: t.importFailed(bank), text: t.importFailedText, action: t.importAction };
      const parts = [
        f.account ? t.importAccount(str(f.account)) : null,
        t.importOps(num(f.parsed)),
        num(f.review) ? t.importReview(num(f.review)) : null,
        num(f.skipped) ? t.importSkipped(num(f.skipped)) : null,
        num(f.duplicates) ? t.importDuplicates(num(f.duplicates)) : null,
      ].filter(Boolean);
      const text = parts.join(", ");
      return {
        title: t.imported(bank),
        text: text.charAt(0).toUpperCase() + text.slice(1) + ".",
        action: t.importAction,
      };
    }
    case "insight":
      return { title: str(f.title), text: str(f.text), action: str(f.actionLabel) || t.open };
    case "income_ends":
      return {
        title: t.incomeEnds(str(f.name)),
        text: t.incomeEndsText(dayWords(n.date), formatMoney(num(f.amount))),
        action: t.incomeEndsAction,
      };
    case "weekly":
      return {
        title: t.weekly(formatMoney(num(f.amount))),
        text: t.weeklyText,
        action: t.weeklyAction,
      };
    case "budget":
      return {
        title: f.over ? t.budgetOver(str(f.name)) : t.budgetNear(str(f.name)),
        text: t.budgetText(formatMoney(num(f.spent)), formatMoney(num(f.limit))),
        action: t.budgetAction,
      };
    case "unusual":
      return {
        title: t.unusual(str(f.merchant)),
        text: t.unusualText(
          formatMoney(num(f.amount)),
          str(f.category),
          formatMoney(num(f.typical)),
        ),
        action: t.unusualAction,
      };
    case "gap_ahead":
      return {
        title: f.level === "deep" ? t.gapDeep : t.gapAhead,
        text: str(f.message) + ".",
        action: t.gapAction,
      };
    default:
      return { title: str(f.title) || t.title, text: str(f.text), action: t.open };
  }
}

/** What the badge shows: nothing at 0, «9+» above nine. */
export const badgeText = (unread: number) =>
  unread <= 0 ? "" : unread > 9 ? "9+" : String(unread);
