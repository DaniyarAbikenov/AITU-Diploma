type Odds = { chance: number; delaysKnown: boolean; delaysVary?: boolean; limitDaily?: number };
type Mode = "normal" | "needs" | "survival";

/** The "chance it lasts" line under the daily limit. Only the normal mode with a payout ahead, a known history of
 * payouts and dates that really vary shows it (with stable dates it is always near 100 % and says nothing about
 * unplanned spending); a figure is never rounded up to a certainty (99 % at most, 1 % at least). */
export function chancePercent(
  odds: Odds | null | undefined,
  mode: Mode,
  horizon: "income" | "fixed",
): number | null {
  if (!odds || mode !== "normal" || horizon !== "income" || !odds.delaysKnown || !odds.delaysVary)
    return null;
  if (!Number.isFinite(odds.chance)) return null;
  return Math.min(99, Math.max(1, Math.round(odds.chance * 100)));
}

/** The limit that holds if the payout comes late as it did before: shown only when it is lower than the main one. */
export function lateLimit(
  odds: Odds | null | undefined,
  limitDaily: number,
  mode: Mode,
  horizon: "income" | "fixed",
): number | null {
  if (chancePercent(odds, mode, horizon) === null || odds?.limitDaily === undefined) return null;
  return odds.limitDaily < limitDaily ? odds.limitDaily : null;
}
