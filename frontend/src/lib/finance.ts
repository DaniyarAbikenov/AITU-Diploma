import type { Status } from "@/api/types";


/** Monthly payment for a 0%-installment or annuity credit. */
export function monthlyPayment(price: number, months: number, annualRate: number) {
  if (annualRate === 0) return Math.round(price / months);
  const r = annualRate / 12;
  return Math.round((price * r) / (1 - Math.pow(1 + r, -months)));
}


export function scoreStatus(score: number): Status { return score >= 70 ? "ok" : score >= 45 ? "warn" : "risk"; }
