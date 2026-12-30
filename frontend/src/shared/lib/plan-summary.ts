import type { PaceOutcome, PlanSummary } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";

const t = ru.planSummary;

/** Formatters the screen passes in: the words here never compute money (SoT-003, SoT-010, SoT-018). */
export interface Fmt {
  money: (n: number) => string;
  day: (iso: string) => string;
  percent: (v: number) => string;
}

export type Pace = "plan" | "fact";

export interface SummaryText {
  /** What happens and why. */
  lead: string[];
  /** Ways out, one sentence; empty when nothing goes below zero. */
  fixes: string | null;
}

function paceName(s: PlanSummary, pace: Pace, o: PaceOutcome, f: Fmt): string {
  if (pace === "fact") return t.fact(f.money(o.daily));
  return s.basis === "stated" ? t.stated(f.money(o.daily)) : t.usual(f.money(o.daily));
}

function outcomeOf(s: PlanSummary, pace: Pace): PaceOutcome | null {
  return pace === "fact" ? s.fact : s.plan;
}

function holds(s: PlanSummary, pace: Pace, o: PaceOutcome, f: Fmt): string {
  return t.holds(paceName(s, pace, o, f), f.money(o.minBalance), f.day(o.minDate));
}

function payment(p: PaceOutcome["cause"][number], f: Fmt): string {
  return t.payment(p.name, f.money(p.amount), f.day(p.date));
}

/** The summary in words: a short connected text instead of a pile of hints. */
export function summaryText(s: PlanSummary, f: Fmt): SummaryText {
  const main = s.focus;
  const other: Pace = main === "fact" ? "plan" : "fact";
  const o = outcomeOf(s, main)!;
  const lead: string[] = [];
  let fixes: string | null = null;
  if (!o.firstNegative) {
    lead.push(holds(s, main, o, f));
  } else {
    const pace = paceName(s, main, o, f);
    lead.push(
      o.recovers
        ? t.recovers(pace, f.day(o.firstNegative), f.money(o.shortfall))
        : t.stays(pace, f.day(o.firstNegative), f.day(o.minDate), f.money(o.shortfall)),
    );
    lead.push(
      o.cause.length
        ? t.cause(
            o.cause.length,
            o.cause.map((p) => payment(p, f)).join(", "),
            o.nextIncome ? f.day(o.nextIncome) : null,
          )
        : t.noCause,
    );
    if (s.fixes?.paymentsExceed) lead.push(t.paymentsExceed);
    const ways: string[] = [];
    if (s.fixes?.dailyCap != null) ways.push(t.cap(f.money(s.fixes.dailyCap)));
    if (s.fixes?.setAside) ways.push(t.setAside(f.money(s.fixes.setAside)));
    if (o.cause.length && o.nextIncome) ways.push(t.move(o.cause[0].name, f.day(o.nextIncome)));
    if (ways.length) fixes = ways.length === 1 ? t.oneWay(ways[0]) : t.ways(ways.join("; "));
  }
  const alt = outcomeOf(s, other);
  if (alt) {
    if (!alt.firstNegative) lead.push(holds(s, other, alt, f));
    else if (alt.firstNegative !== o.firstNegative)
      lead.push(
        t.other(
          paceName(s, other, alt, f),
          !!o.firstNegative && alt.firstNegative > o.firstNegative,
          f.day(alt.firstNegative),
        ),
      );
  }
  return { lead, fixes };
}

/** The pace the chart opens with: the one the summary speaks of. */
export function initialPace(s: PlanSummary | null | undefined): Pace {
  return s?.focus === "fact" && s.fact ? "fact" : "plan";
}
