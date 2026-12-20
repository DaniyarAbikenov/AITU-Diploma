import { ru } from "@/shared/i18n/ru";
import { formatPercent } from "@/shared/lib/format";
import { moneyIn } from "@/shared/model/model";

/** A figure of a trace in the unit it has: tenge or the account currency, days, plain number. */
export function amountText(amount: number | null, unit: string, currency = "KZT"): string {
  if (amount === null) return "—";
  if (unit === "days") return ru.live.home.reserveDays(amount);
  if (unit === "months") return ru.reserve.months(amount);
  if (unit === "money") return moneyIn(amount, currency);
  if (unit === "percent") return formatPercent(amount);
  return String(amount);
}
