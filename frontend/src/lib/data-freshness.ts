import type { Account } from "@/api/types";
import { daysBetween } from "./safe-to-spend";
import { usableAccount } from "./navigator-live";

/** Data is fresh when the oldest account in the calculation is known up to yesterday or later. */
export const STALE_AFTER_DAYS = 1;

export type Freshness = {
  /** True when the numbers rest on out-of-date or unknown data and must be marked "предварительно". */
  stale: boolean;
  /** The oldest "data up to" date among the accounts in the calculation; null when none of them has a date. */
  through: string | null;
};

/** Freshness of the money picture: the oldest balance/statement date of the accounts that count (BR-02: no date
 * means no confidence). With no usable account there is nothing to rely on, so the result is stale. */
export function dataFreshness(accounts: Account[], today: string): Freshness {
  const dates = accounts.filter(usableAccount).map((a) => a.balanceAsOf ?? null);
  if (!dates.length || dates.some((d) => d === null)) return { stale: true, through: null };
  const through = (dates as string[]).reduce((a, b) => (a < b ? a : b));
  return { stale: daysBetween(through, today) > STALE_AFTER_DAYS, through };
}
