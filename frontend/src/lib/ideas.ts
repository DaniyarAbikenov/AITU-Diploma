import type { IdeaDecision, IdeaLoan, IdeaMetrics, IdeaShare, Ideas } from "@/api/types";
import type { Fmt } from "./plan-summary";

/** «Проверить идею»: words for what the server computed (services/decisions, SoT-018); no money is computed here. */

export const STORAGE_KEY = "plan.ideas";
export type IdeaType = IdeaDecision["type"];

export function blank(type: IdeaType, today: string, loanId?: string): IdeaDecision {
  const base = { enabled: true, name: "", amount: null, date: today };
  if (type === "prepay") return { ...base, type, loanId: loanId ?? null, mode: "term" };
  if (type === "purchase") return { ...base, type, months: null };
  return { ...base, type, direction: type === "once" ? "income" : "expense", months: null };
}

/** Decisions ready to send: an empty amount (unknown) or a repayment without a loan is not a decision yet. */
export function ready(list: IdeaDecision[]): IdeaDecision[] {
  return list.filter(
    (d) => d.amount != null && d.amount > 0 && (d.type !== "prepay" || !!d.loanId),
  );
}

/** The saved list from localStorage; anything broken is dropped, never guessed. */
export function load(raw: string | null): IdeaDecision[] {
  if (!raw) return [];
  try {
    const v: unknown = JSON.parse(raw);
    if (!Array.isArray(v)) return [];
    return v.filter(
      (d): d is IdeaDecision =>
        !!d &&
        typeof d === "object" &&
        ["purchase", "once", "monthly", "prepay"].includes((d as IdeaDecision).type) &&
        typeof (d as IdeaDecision).date === "string",
    );
  } catch {
    return [];
  }
}

function dipLine(b: IdeaMetrics, r: IdeaMetrics, f: Fmt): string {
  if (!b.firstNegative && !r.firstNegative)
    return `Остаток не уходит в минус ни сейчас, ни с этими решениями.`;
  if (!b.firstNegative && r.firstNegative)
    return `С этими решениями деньги закончатся примерно ${f.day(r.firstNegative)}, а без них хватает на весь срок.`;
  if (b.firstNegative && !r.firstNegative)
    return `Эти решения убирают уход в минус: без них деньги закончились бы примерно ${f.day(b.firstNegative)}.`;
  if (b.firstNegative === r.firstNegative)
    return `День ухода в минус не меняется: примерно ${f.day(r.firstNegative!)}.`;
  return `Минус наступит ${r.firstNegative! > b.firstNegative! ? "позже" : "раньше"}: примерно ${f.day(r.firstNegative!)} вместо ${f.day(b.firstNegative!)}.`;
}

/** The verdict on the whole set, in a few sentences. */
export function verdict(x: Ideas, days: number, f: Fmt): string[] {
  const b = x.base,
    r = x.result;
  return [
    dipLine(b, r, f),
    `Самый низкий остаток: ${f.money(r.minBalance)} вместо ${f.money(b.minBalance)}, через ${days} дней на счетах будет около ${f.money(r.endBalance)} вместо ${f.money(b.endBalance)}.`,
    `Шанс хоть раз уйти в минус: ${f.percent(r.pShortfall)} вместо ${f.percent(b.pShortfall)}.`,
  ];
}

export interface Row {
  label: string;
  before: string;
  after: string;
  better: boolean | null;
}

/** Before and after, for the table; `better` says which way the change goes (null: no change). */
export function rows(x: Ideas, f: Fmt): Row[] {
  const b = x.base,
    r = x.result;
  const cmp = (a: number, c: number, higherIsBetter = true): boolean | null =>
    a === c ? null : higherIsBetter ? c > a : c < a;
  const month = (v: number) => `${String(v).replace(".", ",")} мес.`;
  return [
    {
      label: "Самый низкий остаток",
      before: f.money(b.minBalance),
      after: f.money(r.minBalance),
      better: cmp(b.minBalance, r.minBalance),
    },
    {
      label: "Остаток в конце срока",
      before: f.money(b.endBalance),
      after: f.money(r.endBalance),
      better: cmp(b.endBalance, r.endBalance),
    },
    {
      label: "Шанс уйти в минус",
      before: f.percent(b.pShortfall),
      after: f.percent(r.pShortfall),
      better: cmp(b.pShortfall, r.pShortfall, false),
    },
    {
      label: "Индекс устойчивости",
      before: `${b.score} / 100`,
      after: `${r.score} / 100`,
      better: cmp(b.score, r.score),
    },
    {
      label: "Подушка в конце срока",
      before: month(b.runwayMonths),
      after: month(r.runwayMonths),
      better: cmp(b.runwayMonths, r.runwayMonths),
    },
    {
      label: "Кредиты от дохода",
      before: f.percent(b.dti),
      after: f.percent(r.dti),
      better: cmp(b.dti, r.dti, false),
    },
  ];
}

/** What one decision does inside the set. */
export function shareLine(s: IdeaShare | undefined, f: Fmt): string | null {
  if (!s) return null;
  if (s.endDelta === 0 && s.minDelta === 0) return "В этом сроке почти ничего не меняет.";
  const dir = (v: number) => (v >= 0 ? `+${f.money(v)}` : `−${f.money(-v)}`);
  const parts = [`к концу срока ${dir(s.endDelta)}`, `в самой низкой точке ${dir(s.minDelta)}`];
  if (s.pDelta)
    parts.push(
      `шанс минуса ${s.pDelta > 0 ? "+" : "−"}${Math.round(Math.abs(s.pDelta) * 100)} п. п.`,
    );
  const line = `Вклад этой идеи: ${parts.join(", ")}`;
  return line.endsWith(".") ? line : `${line}.`;
}

/** What an early repayment does to its loan. */
export function loanLine(l: IdeaLoan | undefined, f: Fmt): string | null {
  if (!l) return null;
  if (l.monthsAfter === 0)
    return `«${l.name}» закроется полностью: уйдёт ${f.money(l.paid)}, проценты меньше примерно на ${f.money(l.interestSaved)}.`;
  const saved =
    l.interestSaved > 0 ? `, проценты меньше примерно на ${f.money(l.interestSaved)}` : "";
  if (l.paymentAfter !== l.paymentBefore)
    return `Платёж по «${l.name}» станет ${f.money(l.paymentAfter)} вместо ${f.money(l.paymentBefore)}${saved}.`;
  if (l.monthsBefore != null && l.monthsAfter != null)
    return `«${l.name}» закроется на ${l.monthsBefore - l.monthsAfter} мес. раньше: через ${l.monthsAfter} мес. вместо ${l.monthsBefore}${saved}.`;
  return `«${l.name}»: досрочно ${f.money(l.paid)}${saved}.`;
}
