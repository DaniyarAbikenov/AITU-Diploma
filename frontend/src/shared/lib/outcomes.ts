import type { BalanceForecast, BalancePoint } from "@/shared/api/types";

/** ADR-0003: a spread of futures is shown after about 90 days of history. */
export const MIN_HISTORY_DAYS = 90;

/** Whether the money lasts to the payout, by where the percentiles cross zero. */
export type Verdict = "lasts" | "rarelyShort" | "oftenShort" | "mostlyShort";

export interface Outcomes {
  until: string;
  historyDays: number;
  verdict: Verdict;
  /** Balance on the eve of the payout, tenge; negative = not enough. p10, p25, p75, p90. */
  bad: number;
  from: number;
  to: number;
  good: number;
}

const round = (v: number) => {
  const step = Math.abs(v) >= 10_000 ? 1000 : 100;
  return Math.round(v / step) * step || 0;
};

/** The futures of the balance forecast on the eve of the next payout (`until` of the money plan). Read, not computed:
 * the percentiles are the server's. null when they would mislead: no payout ahead, a short history, everyday spending
 * taken as stated (every future spends the same), or no spread at all. */
export function outcomes(
  forecast: BalanceForecast | undefined,
  payout: { until: string; horizon: "income" | "fixed" } | null | undefined,
): Outcomes | null {
  if (!forecast || payout?.horizon !== "income") return null;
  const historyDays = forecast.historyDays ?? 0;
  if (historyDays < MIN_HISTORY_DAYS) return null;
  // with stated daily needs the spread is in `history`, the same forecast at the pace of the last months
  const points: BalancePoint[] | null | undefined =
    forecast.spendBasis === "stated" ? forecast.history : forecast.days;
  const at = points?.find((p) => p.date === payout.until);
  if (!at || payout.until <= forecast.as_of || at.p10 === at.p90) return null;
  const verdict: Verdict =
    at.p10 >= 0
      ? "lasts"
      : at.p25 >= 0
        ? "rarelyShort"
        : at.p50 >= 0
          ? "oftenShort"
          : "mostlyShort";
  return {
    until: payout.until,
    historyDays,
    verdict,
    bad: round(at.p10),
    from: round(at.p25),
    to: round(at.p75),
    good: round(at.p90),
  };
}
