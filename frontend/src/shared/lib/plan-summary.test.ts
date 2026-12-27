import { describe, expect, it } from "vitest";
import type { PaceOutcome, PlanSummary } from "@/shared/api/types";
import { initialPace, summaryText } from "./plan-summary";

const f = {
  money: (n: number) => `${n} ₸`,
  day: (d: string) => d,
  percent: (v: number) => `${Math.round(v * 100)}%`,
};
const ok = (over: Partial<PaceOutcome> = {}): PaceOutcome => ({
  daily: 7000,
  firstNegative: null,
  shortfall: 0,
  recovers: true,
  minBalance: 175000,
  minDate: "2027-02-13",
  nextIncome: null,
  cause: [],
  pShortfall: 0,
  ...over,
});
const base: PlanSummary = {
  basis: "stated",
  plan: ok(),
  fact: null,
  focus: "plan",
  fixes: null,
  runwayMonths: 1.4,
  dti: 0.24,
};

describe("summaryText", () => {
  it("says the money holds and names the lowest point", () => {
    const t = summaryText(base, f);
    expect(t.lead).toEqual([
      "По плану (7000 ₸ в день): денег хватает. Минимум ≈ 175000 ₸, 2027-02-13.",
    ]);
    expect(t.fixes).toBeNull();
  });

  it("explains a dip at the recent pace: when, how much, why and how to avoid it", () => {
    const s: PlanSummary = {
      ...base,
      focus: "fact",
      fact: ok({
        daily: 11256,
        firstNegative: "2027-02-10",
        shortfall: 60000,
        nextIncome: "2027-02-15",
        cause: [
          { date: "2027-02-05", name: "Рассрочка", amount: 45000 },
          { date: "2027-02-03", name: "Аренда", amount: 30000 },
        ],
      }),
      fixes: { dailyCap: 9500, setAside: 60000, paymentsExceed: false },
    };
    const t = summaryText(s, f);
    expect(t.lead[0]).toBe(
      "Как за 3 месяца (≈ 11256 ₸ в день): деньги закончатся примерно 2027-02-10. В самой низкой точке не будет хватать около 60000 ₸, потом поступления вернут остаток в плюс.",
    );
    expect(t.lead[1]).toBe(
      "Перед этим уходят платежи «Рассрочка» 45000 ₸ 2027-02-05, «Аренда» 30000 ₸ 2027-02-03, а ближайший доход придёт только 2027-02-15.",
    );
    expect(t.lead[2]).toContain("По плану (7000 ₸ в день): денег хватает");
    expect(t.fixes).toBe(
      "Чтобы не уйти в минус, хватит одного из вариантов: тратить не больше 9500 ₸ в день; заранее отложить 60000 ₸; перенести «Рассрочка» на после 2027-02-15.",
    );
    expect(initialPace(s)).toBe("fact");
  });

  it("speaks of the usual pace when there are no stated needs and of everyday spending without payments", () => {
    const s: PlanSummary = {
      ...base,
      basis: "history",
      runwayMonths: null,
      dti: 0,
      plan: ok({
        daily: 5000,
        firstNegative: "2027-01-20",
        shortfall: 10000,
        recovers: false,
        minDate: "2027-03-01",
      }),
      fixes: { dailyCap: null, setAside: 10000, paymentsExceed: true },
    };
    const t = summaryText(s, f);
    expect(t.lead).toEqual([
      "В обычном темпе (≈ 5000 ₸ в день): деньги закончатся примерно 2027-01-20 и до конца срока в плюс не вернутся: к 2027-03-01 минус дойдёт примерно до 10000 ₸.",
      "До 2027-01-20 крупных платежей нет, деньги уходят на ежедневные траты. Дальше обязательные платежи больше, чем деньги на счетах и ожидаемый доход, так что экономией на мелочах это не исправить.",
    ]);
    expect(t.fixes).toBe(
      "Чтобы не уйти в минус, можно добавить около 10000 ₸ (дополнительный доход или перенос платежей).",
    );
    expect(initialPace(s)).toBe("plan");
  });
});
