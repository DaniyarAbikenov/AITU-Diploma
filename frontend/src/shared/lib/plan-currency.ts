/** A payment or an income keeps its amounts in its own currency. Calculations read them in tenge at the official
 * rate the API sends with the item (`rate`, tenge per unit); screens show the entered currency. */
type PlanItem = { currency?: string; rate?: number };

export const isForeign = (x: PlanItem) => !!x.currency && x.currency !== "KZT";

export const inTenge = (x: PlanItem, amount: number) =>
  isForeign(x) ? Math.round(amount * (x.rate ?? 0) * 100) / 100 : amount;

const SIGN: Record<string, string> = { KZT: "₸", USD: "$", EUR: "€", RUB: "₽" };

/** A field label written for tenge ("Сумма, ₸"), for an amount entered in another currency. */
export const amountLabel = (label: string, currency = "KZT") =>
  label.replace("₸", SIGN[currency] ?? currency);
