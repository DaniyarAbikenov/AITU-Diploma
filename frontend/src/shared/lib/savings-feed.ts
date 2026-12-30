/**
 * Words of the savings stream and the arithmetic of the payday plan window. The server (services/nudge_feed,
 * payday_plan) sends facts; nothing here shames or blames.
 */
import type { AppNotification, FeedMessage, PaydayPlan } from "@/shared/api/types";
import { counted, ru } from "@/shared/i18n/ru";
import { formatMoney } from "./format";
import { dayWords } from "./notifications";

const t = ru.nudges;

export type Thread = "savings" | "payments" | "data";
export const THREADS: Thread[] = ["savings", "payments", "data"];

/** Which stream an event of GET /notifications belongs to. */
export function threadOf(n: AppNotification): Thread {
  if (n.kind === "review" || n.kind === "import") return "data";
  if (n.kind === "insight" && n.facts.tip === true) return "savings"; // plan, goal and saving tips
  if (n.kind === "insight" && /^(transactions|profile)/.test(n.target)) return "data";
  return "payments";
}

const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const str = (v: unknown) => (typeof v === "string" ? v : "");
const day = (v: unknown) => (str(v) ? dayWords(str(v)) : "");

export const daysWords = (n: number) => counted(n, ru.units.day);

export function feedWords(m: FeedMessage): { title: string; lines: string[] } {
  const f = m.facts;
  const name = str(f.name);
  switch (m.kind) {
    case "payday_plan": {
      // a plan that was applied without ever being shown carries the saved sum only
      if (f.received === undefined)
        return { title: t.planTitle, lines: [t.plan.saved + ": " + formatMoney(num(f.saved))] };
      const heavy = Array.isArray(f.heavy) ? (f.heavy as Record<string, unknown>[]) : [];
      const lines = [
        typeof f.perDayLater === "number"
          ? t.perDayStaged(
              day(f.perDayUntil),
              formatMoney(Math.floor(num(f.perDay))),
              formatMoney(Math.floor(f.perDayLater)),
            )
          : t.perDay(day(f.until), formatMoney(Math.floor(num(f.perDay)))),
      ];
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
      if (typeof f.chance === "number")
        lines.push(
          t.chance(
            f.chance,
            day(f.chanceUntil),
            typeof f.chancePlan === "number" ? f.chancePlan : null,
          ),
        );
      return { title: t.payday(formatMoney(num(f.received)), formatMoney(num(f.saved))), lines };
    }
    case "milestone":
      return {
        title:
          num(f.days) <= 0 ? t.milestoneToday(name) : t.milestone(name, daysWords(num(f.days))),
        lines: [t.milestoneText(formatMoney(num(f.left)), formatMoney(num(f.total)))],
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
  // the money by the end of each stretch between planned incomes; the last one is the whole period
  const left = plan.stages.map((s) => ({ ...s, money: s.money - saved }));
  const last = left.at(-1);
  if (!last) return { saved, living: 0, perDay: 0, tooMuch: saved > 0 };
  const living = last.money;
  const short = left.some((s, i) => i < left.length - 1 && saved > 0 && s.money < s.needs);
  last.money = living - Math.min(plan.cushion ?? 0, Math.max(0, living));
  const rate = (s: { money: number; days: number }) => Math.max(0, s.money) / s.days;
  const tight = left.reduce((a, b) => (rate(b) <= rate(a) ? b : a));
  const later = left.slice(left.indexOf(tight) + 1);
  return {
    saved,
    living,
    perDay: Math.floor(rate(tight)),
    ...(later.length > 0 && {
      perDayUntil: tight.until,
      perDayLater: Math.floor(
        Math.min(
          ...later.map(
            (s) => Math.max(0, s.money - Math.max(0, tight.money)) / (s.days - tight.days),
          ),
        ),
      ),
    }),
    tooMuch: short || living < (plan.needs ?? 0),
  };
}
