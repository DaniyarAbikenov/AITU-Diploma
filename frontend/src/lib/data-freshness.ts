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

/** A soft reminder starts later than the "предварительно" mark: the mark appears after a day, the nudge after three. */
export const REMIND_AFTER_DAYS = 3;

export type StaleBalance = { account: Account; daysOld: number | null };

/** Accounts whose balance the user should re-enter: confirmed and typed, with no date or a date older than the
 * threshold. Deposits are left out (their balance does not move by itself). The oldest come first. */
export function staleBalances(
  accounts: Account[],
  today: string,
  after = REMIND_AFTER_DAYS,
): StaleBalance[] {
  return accounts
    .filter((a) => a.confirmed && a.kind && a.kind !== "deposit")
    .map((account) => ({
      account,
      daysOld: account.balanceAsOf ? daysBetween(account.balanceAsOf, today) : null,
    }))
    .filter((x) => x.daysOld === null || x.daysOld > after)
    .sort((a, b) => (b.daysOld ?? Infinity) - (a.daysOld ?? Infinity));
}

/** Snoozed until tomorrow: the date the user pressed "later" is kept per user, in this browser only. */
const snoozeKey = (userId: string) => `remind-snooze:${userId}`;
export function remindSnoozed(userId: string, today: string): boolean {
  try {
    return localStorage.getItem(snoozeKey(userId)) === today;
  } catch {
    return false;
  }
}
export function snoozeReminder(userId: string, today: string) {
  try {
    localStorage.setItem(snoozeKey(userId), today);
  } catch {
    // private mode: the nudge simply comes back on the next visit
  }
}
