import { describe, expect, it } from "vitest";
import type { PaceOutcome, PlanSummary } from "@/api/types";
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
      "По вашему плану (7000 ₸ в день) денег хватает, самый низкий остаток будет около 175000 ₸ 2027-02-13.",
    ]);
    expect(t.fixes).toBeNull();
    expect(t.footer).toEqual([
      "Если доход пропадёт, денег на счетах хватит примерно на 1,4 мес. обязательных расходов.",
      "Кредиты и рассрочки забирают 24% дохода.",
    ]);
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
      "Если тратить как за последние 3 месяца (около 11256 ₸ в день), деньги закончатся примерно 2027-02-10. В самой низкой точке не будет хватать около 60000 ₸, потом поступления вернут остаток в плюс.",
    );
    expect(t.lead[1]).toBe(
      "Перед этим уходят платежи «Рассрочка» 45000 ₸ 2027-02-05, «Аренда» 30000 ₸ 2027-02-03, а ближайший доход придёт только 2027-02-15.",
    );
    expect(t.lead[2]).toContain("По вашему плану (7000 ₸ в день) денег хватает");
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
      "В вашем обычном темпе (около 5000 ₸ в день) деньги закончатся примерно 2027-01-20 и до конца срока в плюс не вернутся: к 2027-03-01 минус дойдёт примерно до 10000 ₸.",
      "Крупных платежей перед этим нет: деньги уходят на ежедневные траты.",
      "Даже без повседневных трат обязательные платежи больше, чем деньги на счетах и ожидаемый доход, так что экономией на мелочах это не исправить.",
    ]);
    expect(t.fixes).toBe("Чтобы не уйти в минус, можно заранее отложить 10000 ₸.");
    expect(t.footer).toEqual([]);
    expect(initialPace(s)).toBe("plan");
  });
});
