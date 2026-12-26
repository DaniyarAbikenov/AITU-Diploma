import { localeOf } from "@/shared/i18n/lang";
/** Seasonal amounts: the form shows 12 amounts, the server keeps multipliers of the usual one. */

export const MONTHS = Array.from({ length: 12 }, (_, i) =>
  new Date(Date.UTC(2026, i, 15))
    .toLocaleDateString(localeOf(), { month: "short", timeZone: "UTC" })
    .replace(".", ""),
);

/** A typical heating year, a starting point to correct, not statistics. */
export const HEATING = [1.4, 1.4, 1.2, 1, 0.7, 0.6, 0.6, 0.6, 0.7, 0.9, 1.2, 1.4];

export const amountsOf = (season: number[] | null | undefined, base: number) =>
  MONTHS.map((_, i) => (season ? String(Math.round(season[i]! * base)) : ""));

export const heating = (base: number) =>
  HEATING.map((m) => String(Math.round((base * m) / 100) * 100));

/** null = the same every month. An empty month is the usual amount. */
export function seasonOf(amounts: string[], base: number): number[] | null {
  if (!(base > 0) || amounts.every((a) => a === "" || Number(a) === base)) return null;
  return amounts.map((a) => (a === "" ? 1 : Number(a) / base));
}

export const offMonths = (season: number[] | null | undefined) =>
  MONTHS.filter((_, i) => season?.[i] === 0);
