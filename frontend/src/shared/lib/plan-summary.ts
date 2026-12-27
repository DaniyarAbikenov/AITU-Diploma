import type { PaceOutcome, PlanSummary } from "@/shared/api/types";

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
  if (pace === "fact") return `Как за 3 месяца (≈ ${f.money(o.daily)} в день)`;
  return s.basis === "stated"
    ? `По плану (${f.money(o.daily)} в день)`
    : `В обычном темпе (≈ ${f.money(o.daily)} в день)`;
}

function outcomeOf(s: PlanSummary, pace: Pace): PaceOutcome | null {
  return pace === "fact" ? s.fact : s.plan;
}

function holds(s: PlanSummary, pace: Pace, o: PaceOutcome, f: Fmt): string {
  return `${paceName(s, pace, o, f)}: денег хватает. Минимум ≈ ${f.money(o.minBalance)}, ${f.day(o.minDate)}.`;
}

function payment(p: PaceOutcome["cause"][number], f: Fmt): string {
  return `«${p.name}» ${f.money(p.amount)} ${f.day(p.date)}`;
}

const EXCEED =
  "Дальше обязательные платежи больше, чем деньги на счетах и ожидаемый доход, так что экономией на мелочах это не исправить.";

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
    lead.push(
      `${paceName(s, main, o, f)}: деньги закончатся примерно ${f.day(o.firstNegative)}` +
        (o.recovers
          ? `. В самой низкой точке не будет хватать около ${f.money(o.shortfall)}, потом поступления вернут остаток в плюс.`
          : ` и до конца срока в плюс не вернутся: к ${f.day(o.minDate)} минус дойдёт примерно до ${f.money(o.shortfall)}.`),
    );
    const exceed = !!s.fixes?.paymentsExceed;
    if (o.cause.length) {
      lead.push(
        `Перед этим уходят ${o.cause.length === 1 ? "платёж" : "платежи"} ${o.cause.map((p) => payment(p, f)).join(", ")}` +
          (o.nextIncome
            ? `, а ближайший доход придёт только ${f.day(o.nextIncome)}.`
            : ", а дохода до конца срока не ожидается."),
      );
      if (exceed) lead.push(EXCEED);
    } else if (exceed) {
      // the dip is deeper than the days before it: say when the big payments are not, then why the money still runs out
      lead.push(
        `До ${f.day(o.firstNegative)} крупных платежей нет, деньги уходят на ежедневные траты. ${EXCEED}`,
      );
    } else {
      lead.push("Крупных платежей перед этим нет: деньги уходят на ежедневные траты.");
    }
    const ways: string[] = [];
    if (s.fixes?.dailyCap != null)
      ways.push(`тратить не больше ${f.money(s.fixes.dailyCap)} в день`);
    if (s.fixes?.setAside)
      ways.push(
        s.fixes.paymentsExceed
          ? `добавить около ${f.money(s.fixes.setAside)} (дополнительный доход или перенос платежей)`
          : `заранее отложить ${f.money(s.fixes.setAside)}`,
      );
    if (o.cause.length && o.nextIncome)
      ways.push(`перенести ${`«${o.cause[0].name}»`} на после ${f.day(o.nextIncome)}`);
    if (ways.length)
      fixes =
        ways.length === 1
          ? `Чтобы не уйти в минус, можно ${ways[0]}.`
          : `Чтобы не уйти в минус, хватит одного из вариантов: ${ways.join("; ")}.`;
  }
  const alt = outcomeOf(s, other);
  if (alt) {
    if (!alt.firstNegative) lead.push(holds(s, other, alt, f));
    else if (alt.firstNegative !== o.firstNegative)
      lead.push(
        `${paceName(s, other, alt, f)}: минус наступит ${o.firstNegative && alt.firstNegative > o.firstNegative ? "позже" : "раньше"}, примерно ${f.day(alt.firstNegative)}.`,
      );
  }
  return { lead, fixes };
}

/** The pace the chart opens with: the one the summary speaks of. */
export function initialPace(s: PlanSummary | null | undefined): Pace {
  return s?.focus === "fact" && s.fact ? "fact" : "plan";
}
