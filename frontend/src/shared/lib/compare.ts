/** «Сравнить два варианта»: what to send to the server and the words for what it computed (services/decisions,
 * SoT-018). No money is computed here but the difference between two of the server's figures. */
import type { IdeaDecision, IdeaLoan, IdeaMetrics } from "@/shared/api/types";
import { addDays } from "./safe-to-spend";
import type { Fmt } from "./plan-summary";

export type Scenario = "loan" | "usd" | "own";

export interface CompareForm {
  loanId: string | null;
  amount: number | null;
  /** The day of the second variant: repay or exchange later. */
  later: string;
  usd: number | null;
  /** The day the dollars are in hand. */
  got: string;
  rateLow: number | null;
  rateHigh: number | null;
  /** «Свои»: one decision for each variant, null is «ничего не делать». */
  own: [IdeaDecision | null, IdeaDecision | null];
}

export interface Plan {
  names: [string, string];
  /** The variants as sent: the second one is sent twice (lowest and highest rate) when `range`. */
  variants: IdeaDecision[][];
  range: boolean;
}

/** The last day of the month `ahead` months after today's one. */
export function endOfMonth(today: string, ahead: number): string {
  const [y, m] = today.split("-").map(Number);
  return new Date(Date.UTC(y, m + ahead, 0)).toISOString().slice(0, 10);
}

export function blankDecision(
  type: IdeaDecision["type"],
  today: string,
  loanId?: string,
): IdeaDecision {
  const base = { enabled: true, name: "", amount: null, date: addDays(today, 1) };
  if (type === "prepay") return { ...base, type, loanId: loanId ?? null, mode: "term" };
  if (type === "purchase") return { ...base, type, months: null };
  return { ...base, type, direction: "expense", months: null };
}

export function blankForm(today: string, later: string, rate: number | null): CompareForm {
  const around = (k: number) => (rate ? Math.round(rate * k) : null);
  return {
    loanId: null,
    amount: null,
    later,
    usd: null,
    got: today,
    rateLow: around(0.95),
    rateHigh: around(1.05),
    own: [null, null],
  };
}

const complete = (d: IdeaDecision | null) =>
  !d || (d.amount != null && d.amount > 0 && (d.type !== "prepay" || !!d.loanId));

/** What to ask the server, or null while something needed is not filled in yet. */
export function plan(
  scenario: Scenario,
  f: CompareForm,
  today: string,
  day: (iso: string) => string,
): Plan | null {
  if (scenario === "loan") {
    if (!f.loanId || !f.amount || f.later <= today) return null;
    const pay = (date: string): IdeaDecision => ({
      type: "prepay",
      enabled: true,
      name: "",
      amount: f.amount,
      date,
      loanId: f.loanId,
      mode: "term",
    });
    return {
      names: ["Сейчас", `${day(f.later)}`],
      variants: [[pay(today)], [pay(f.later)]],
      range: false,
    };
  }
  if (scenario === "usd") {
    if (!f.usd || !f.rateLow || !f.rateHigh || f.later <= f.got) return null;
    const swap = (until: string, rate: number | null): IdeaDecision => ({
      type: "exchange",
      enabled: true,
      name: "",
      amount: f.usd,
      date: f.got,
      until,
      rate,
    });
    const low = Math.min(f.rateLow, f.rateHigh),
      high = Math.max(f.rateLow, f.rateHigh);
    return {
      names: ["Сразу", `${day(f.later)}`],
      variants: [[swap(f.got, null)], [swap(f.later, low)], [swap(f.later, high)]],
      range: true,
    };
  }
  const [a, b] = f.own;
  if ((!a && !b) || !complete(a) || !complete(b)) return null;
  return { names: ["А", "Б"], variants: [a ? [a] : [], b ? [b] : []], range: false };
}

const signed = (v: number, f: Fmt) => `${v > 0 ? "+" : "−"}${f.money(Math.abs(v))}`;

/** One or two short sentences: which variant ends richer and which one runs into a gap. */
export function verdict(
  names: [string, string],
  a: IdeaMetrics,
  b: IdeaMetrics[],
  until: string,
  f: Fmt,
): string {
  const diffs = b.map((x) => x.endBalance - a.endBalance);
  const lo = Math.min(...diffs),
    hi = Math.max(...diffs);
  const on = f.day(until);
  const money =
    lo === 0 && hi === 0
      ? `К ${on} остаток одинаковый.`
      : lo < 0 && hi > 0
        ? `К ${on} разница зависит от курса: от ${signed(lo, f)} до ${signed(hi, f)} у «${names[1]}».`
        : lo === hi
          ? `К ${on} «${names[1]}» даёт ${signed(lo, f)}.`
          : `К ${on} «${names[1]}» даёт от ${signed(lo, f)} до ${signed(hi, f)}.`;
  const gapA = !!a.firstNegative,
    gapB = b.some((x) => !!x.firstNegative);
  if (gapA === gapB) return money;
  return `${money} Разрыв есть только у «${names[gapA ? 0 : 1]}».`;
}

/** What an early repayment does to its loan. */
export function loanLine(l: IdeaLoan, f: Fmt): string {
  if (l.monthsAfter === 0)
    return `«${l.name}» закроется: ${f.money(l.paid)}, экономия на процентах ≈ ${f.money(l.interestSaved)}.`;
  const saved = l.interestSaved > 0 ? `, экономия ≈ ${f.money(l.interestSaved)}` : "";
  if (l.paymentAfter !== l.paymentBefore)
    return `«${l.name}»: платёж ${f.money(l.paymentAfter)} вместо ${f.money(l.paymentBefore)}${saved}.`;
  if (l.monthsBefore != null && l.monthsAfter != null)
    return `«${l.name}»: на ${l.monthsBefore - l.monthsAfter} мес. раньше${saved}.`;
  return `«${l.name}»: досрочно ${f.money(l.paid)}${saved}.`;
}
