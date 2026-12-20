import { describe, expect, it } from "vitest";
import type { BalanceForecast } from "@/shared/api/types";
import { outcomes } from "./outcomes";

const point = (p10: number, p25: number, p50: number, p75: number, p90: number) => ({
  date: "2026-01-20",
  p10,
  p25,
  p50,
  p75,
  p90,
});
const forecast = (over: Partial<BalanceForecast> = {}): BalanceForecast =>
  ({
    as_of: "2026-01-05",
    days: [point(2_040, 12_300, 15_000, 19_600, 31_000)],
    riskDays: [],
    payments: [],
    historyDays: 120,
    ...over,
  }) as BalanceForecast;
const payout = { until: "2026-01-20", horizon: "income" as const };

describe("outcomes", () => {
  it("reads the percentiles on the eve of the payout", () => {
    expect(outcomes(forecast(), payout)).toMatchObject({
      verdict: "lasts",
      bad: 2_000,
      from: 12_000,
      to: 20_000,
      good: 31_000,
    });
  });

  it("says how often the money is short", () => {
    const v = (...p: [number, number, number, number, number]) =>
      outcomes(forecast({ days: [point(...p)] }), payout)?.verdict;
    expect(v(-5, 1, 2, 3, 4)).toBe("rarelyShort");
    expect(v(-5, -1, 2, 3, 4)).toBe("oftenShort");
    expect(v(-5, -4, -1, 3, 4)).toBe("mostlyShort");
  });

  it("takes the history pace when the daily needs are stated", () => {
    const stated = forecast({ spendBasis: "stated", history: [point(-9, -8, -7, -6, -5)] });
    expect(outcomes(stated, payout)?.verdict).toBe("mostlyShort");
    expect(outcomes(forecast({ spendBasis: "stated", history: null }), payout)).toBeNull();
  });

  it("says nothing without enough data", () => {
    expect(outcomes(forecast({ historyDays: 89 }), payout)).toBeNull();
    expect(outcomes(forecast(), { ...payout, horizon: "fixed" })).toBeNull();
    expect(outcomes(forecast(), { ...payout, until: "2026-02-01" })).toBeNull();
    expect(outcomes(forecast({ days: [point(5, 5, 5, 5, 5)] }), payout)).toBeNull();
    expect(outcomes(forecast(), null)).toBeNull();
  });
});
