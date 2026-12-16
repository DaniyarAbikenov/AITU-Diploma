/**
 * Words of the savings stream and the arithmetic of the payday plan window. The server (services/nudge_feed,
 * payday_plan) sends facts; nothing here shames or blames.
 */
import type { AppNotification, FeedMessage, PaydayPlan } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatMoney } from "./format";
import { dayWords } from "./notifications";

const t = ru.nudges;

export type Thread = "savings" | "payments" | "data";
export const THREADS: Thread[] = ["savings", "payments", "data"];

/** Which stream an event of GET /notifications belongs to. */
export function threadOf(n: AppNotification): Thread {
  if (n.kind === "review" || n.kind === "import") return "data";
  if (n.kind === "insight" && /^(transactions|profile)/.test(n.target)) return "data";
  return "payments";
}

const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const str = (v: unknown) => (typeof v === "string" ? v : "");
const day = (v: unknown) => (str(v) ? dayWords(str(v)) : "");

const forms = new Intl.PluralRules("ru-RU");
export const daysWords = (n: number) => {
  const f = forms.select(n);
  return `${n} ${f === "one" ? "день" : f === "few" ? "дня" : "дней"}`;
};

export function feedWords(m: FeedMessage): { title: string; lines: string[] } {
  const f = m.facts;
  const name = str(f.name);
  switch (m.kind) {
    case "payday_plan": {
      // a plan that was applied without ever being shown carries the saved sum only
      if (f.received === undefined)
        return { title: t.planTitle, lines: [t.plan.saved + ": " + formatMoney(num(f.saved))] };
      const heavy = Array.isArray(f.heavy) ? (f.heavy as Record<string, unknown>[]) : [];
      const lines = [t.perDay(day(f.until), formatMoney(num(f.perDay)))];
      for (const h of heavy) {
        lines.push(
          t.heavyLine(
            str(h.name),
            day(h.due),
            formatMoney(num(h.amount)),
            formatMoney(num(h.left)),
          ),
        );
        if (h.status !== "full") lines.push(t.partial(formatMoney(num(h.asked))));
      }
      if (typeof f.chance === "number") lines.push(t.chance(f.chance, day(f.chanceUntil)));
      return { title: t.payday(formatMoney(num(f.received)), formatMoney(num(f.saved))), lines };
    }
    case "milestone":
      return {
        title:
          num(f.days) <= 0 ? t.milestoneToday(name) : t.milestone(name, daysWords(num(f.days))),
        lines: [t.milestoneText(formatMoney(num(f.left)), formatMoney(num(f.total)))],
      };
    case "funded":
      return {
        title: t.funded(name),
        lines: [t.fundedText(formatMoney(num(f.total)), day(f.due))],
      };
    case "missed":
      return {
        title: t.missed(name),
        lines: [t.missedText(day(f.due), formatMoney(num(f.saved)), formatMoney(num(f.total)))],
      };
    case "no_income":
      return { title: t.noIncome(name), lines: [t.noIncomeText] };
  }
}

/** What stays to live on with the amounts the person typed: the same arithmetic as services/payday_plan. */
export function planTotals(plan: PaydayPlan, amounts: number[]) {
  const saved = amounts.reduce((a, b) => a + (Number.isFinite(b) ? b : 0), 0);
  const living = (plan.available ?? 0) - (plan.mandatory ?? 0) - saved;
  const cushion = Math.min(plan.cushion ?? 0, Math.max(0, living));
  return {
    saved,
    living,
    perDay: Math.floor(Math.max(0, living - cushion) / Math.max(1, plan.days ?? 1)),
    tooMuch: living < (plan.needs ?? 0),
  };
}
