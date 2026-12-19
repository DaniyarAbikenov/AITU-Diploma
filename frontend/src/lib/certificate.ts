import type { Certificate, CertificateItem } from "@/api/types";

/** What the person decided for one contract of a debt certificate: skip it, add a loan, or the id of a loan. */
export interface Choice {
  action: string;
  name: string;
  kind: "credit" | "installment";
  /** As typed: the certificate has no monthly payment. */
  payment: string;
  day: string;
}

/** The suggested loan is preselected, unless the app's debt is newer than the certificate. */
export function firstChoices(c: Certificate): Choice[] {
  return c.contracts.map((x) => {
    const loan = c.loans.find((l) => l.id === x.loanId);
    const older = !!loan?.debtTypedOn && loan.debtTypedOn > c.issuedOn;
    return {
      action: loan && !older ? loan.id : "skip",
      name: x.title,
      kind: x.title.startsWith("Кредит на Покупки") ? "installment" : "credit",
      payment: "",
      day: "",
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
    const payment = Number(ch.payment);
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
