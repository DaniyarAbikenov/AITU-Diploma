/** The "chance it lasts" line under the daily limit. Only the normal mode with a payout ahead and a known history of
 * payouts shows it; a figure is never rounded up to a certainty (99 % at most, 1 % at least). */
export function chancePercent(
  odds: { chance: number; delaysKnown: boolean } | null | undefined,
  mode: "normal" | "needs" | "survival",
  horizon: "income" | "fixed",
): number | null {
  if (!odds || mode !== "normal" || horizon !== "income" || !odds.delaysKnown) return null;
  if (!Number.isFinite(odds.chance)) return null;
  return Math.min(99, Math.max(1, Math.round(odds.chance * 100)));
}
