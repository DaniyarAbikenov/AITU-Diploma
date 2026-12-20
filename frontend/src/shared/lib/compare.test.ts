import { describe, expect, it } from "vitest";
import type { IdeaMetrics } from "@/shared/api/types";
import { blankDecision, blankForm, endOfMonth, plan, verdict } from "./compare";

const today = "2026-12-16";
const day = (v: string) => v;
const fmt = { money: (v: number) => `${v} ₸`, day, percent: (v: number) => `${v}` };
const m = (endBalance: number, firstNegative: string | null = null): IdeaMetrics => ({
  firstNegative,
  minBalance: 0,
  minDate: today,
  endBalance,
  pShortfall: 0,
  score: 50,
  runwayMonths: 1,
  dti: 0,
});
const form = () => blankForm(today, "2027-01-05", 500);

describe("comparing two variants", () => {
  it("ends at the end of a month ahead", () => {
    expect(endOfMonth(today, 1)).toBe("2027-01-31");
    expect(endOfMonth("2027-01-31", 1)).toBe("2027-02-28");
  });
  it("asks nothing until the figures are there", () => {
    expect(plan("loan", form(), today, day)).toBeNull();
    expect(plan("usd", form(), today, day)).toBeNull();
    expect(plan("own", form(), today, day)).toBeNull();
  });
  it("repays the same sum today or later", () => {
    const p = plan("loan", { ...form(), loanId: "7", amount: 100_000 }, today, day)!;
    expect(p.variants.map((v) => v[0].date)).toEqual([today, "2027-01-05"]);
    expect(p.range).toBe(false);
  });
  it("exchanges at once or waits, at the lowest and the highest rate", () => {
    const p = plan("usd", { ...form(), usd: 1000 }, today, day)!;
    expect(p.variants.map((v) => [v[0].until, v[0].rate])).toEqual([
      [today, null],
      ["2027-01-05", 475],
      ["2027-01-05", 525],
    ]);
  });
  it("compares one decision with doing nothing", () => {
    const buy = { ...blankDecision("purchase", today), amount: 10 };
    const p = plan("own", { ...form(), own: [null, buy] }, today, day)!;
    expect(p.variants).toEqual([[], [buy]]);
  });
  it("says which variant ends richer and which one has a gap", () => {
    expect(verdict(["А", "Б"], m(100), [m(100)], today, fmt)).toContain("одинаковый");
    expect(verdict(["А", "Б"], m(100), [m(150, "2027-01-02")], today, fmt)).toBe(
      "К 2026-12-16 «Б» даёт +50 ₸. Разрыв есть только у «Б».",
    );
    expect(verdict(["А", "Б"], m(100), [m(80), m(130)], today, fmt)).toContain("зависит от курса");
  });
});
