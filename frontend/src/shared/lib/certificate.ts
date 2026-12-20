import type { Certificate, CertificateContract, CertificateItem } from "@/shared/api/types";

/** What the person decided for one contract of a debt certificate: skip it, add a loan, or the id of a loan. */
export interface Choice {
  action: string;
  name: string;
  kind: "credit" | "installment";
  /** Months of the loan: the certificate has no monthly payment, it is counted from them. */
  term: string;
  /** The term is typed, not one of TERMS. */
  customTerm: boolean;
  day: string;
}

export const TERMS = [3, 6, 12, 24];
export const MAX_TERM = 360;

/** The months as a number, or null while they are not usable. */
const months = (term: string): number | null => {
  const n = Number(term);
  return term.trim() && Number.isInteger(n) && n >= 1 && n <= MAX_TERM ? n : null;
};

/**
 * The payment in whole tenge: the amount borrowed over the months. The limit of a card is not a borrowed amount, so
 * there (and when the limit is not known) the debt left is divided. Interest is not in it: the certificate has no rate.
 */
export function termPayment(
  c: CertificateContract,
  term: string,
): { sum: number; payment: number; left: number; whole: boolean } | null {
  const n = months(term);
  if (n == null || !(c.debt > 0)) return null;
  const whole = !c.title.startsWith("Карта") && c.limit != null && c.limit >= c.debt;
  const sum = whole ? c.limit! : c.debt;
  const payment = Math.ceil(sum / n);
  return { sum, payment, left: Math.ceil(c.debt / payment), whole };
}

/** The day most of the known loans are paid on; repaid loans count only when there are no others. */
export function knownDay(loans: Certificate["loans"]): number | null {
  const open = loans.filter((l) => l.debtLeft !== 0);
  const count = new Map<number, number>();
  for (const l of open.length ? open : loans)
    count.set(l.dayOfMonth, (count.get(l.dayOfMonth) ?? 0) + 1);
  let best: number | null = null;
  for (const [day, n] of count) if (best == null || n > count.get(best)!) best = day;
  return best;
}

/** The suggested loan is preselected, unless the app's debt is newer than the certificate. */
export function firstChoices(c: Certificate): Choice[] {
  const day = knownDay(c.loans);
  return c.contracts.map((x) => {
    const loan = c.loans.find((l) => l.id === x.loanId);
    const older = !!loan?.debtTypedOn && loan.debtTypedOn > c.issuedOn;
    return {
      action: loan && !older ? loan.id : "skip",
      name: x.title,
      kind: x.title.startsWith("Кредит на Покупки") ? "installment" : "credit",
      term: "",
      customTerm: false,
      day: day == null ? "" : String(day),
    };
  });
}

export function certificateItems(
  c: Certificate,
  choices: Choice[],
): { items: CertificateItem[]; problem: "twice" | "incomplete" | null } {
  const items: CertificateItem[] = [];
  const used = new Set<string>();
  let problem: "twice" | "incomplete" | null = null;
  c.contracts.forEach((x, i) => {
    const ch = choices[i];
    if (ch.action === "skip") return;
    const base = {
      key: x.key,
      debt: x.debt,
      overdue: x.overdue ?? null,
      closedOn: x.closedOn ?? null,
    };
    if (ch.action !== "new") {
      if (used.has(ch.action)) problem = "twice";
      used.add(ch.action);
      items.push({ ...base, action: "update", loanId: ch.action });
      return;
    }
    const payment = termPayment(x, ch.term)?.payment ?? 0;
    const day = Number(ch.day);
    if (!ch.name.trim() || !(payment > 0) || !Number.isInteger(day) || day < 1 || day > 31)
      problem ??= "incomplete";
    items.push({
      ...base,
      action: "create",
      name: ch.name.trim(),
      kind: ch.kind,
      payment,
      dayOfMonth: day,
    });
  });
  return { items, problem };
}
