import { describe, expect, it } from "vitest";
import type { IdeaMetrics, Ideas } from "@/api/types";
import { blank, load, loanLine, ready, rows, shareLine, verdict } from "./ideas";

const f = {
  money: (n: number) => `${n} ₸`,
  day: (d: string) => d,
  percent: (v: number) => `${Math.round(v * 100)}%`,
};
const m = (o: Partial<IdeaMetrics> = {}): IdeaMetrics => ({
  firstNegative: null,
  minBalance: 100,
  minDate: "2027-01-01",
  endBalance: 500,
  pShortfall: 0,
  score: 70,
  runwayMonths: 2,
  dti: 0.2,
  ...o,
});
const ideas = (base: IdeaMetrics, result: IdeaMetrics): Ideas => ({
  as_of: "2026-12-11",
  model_version: "x",
  base,
  result,
  each: [],
  loans: [],
  basePoints: [],
  points: [],
});

describe("ideas", () => {
  it("sends only decisions with an amount, and a repayment only with its loan", () => {
    const a = blank("purchase", "2026-12-11");
    const b = { ...blank("prepay", "2026-12-11"), amount: 5 };
    const c = { ...blank("once", "2026-12-11"), amount: 7 };
    expect(a.amount).toBeNull();
    expect(c.direction).toBe("income");
    expect(ready([a, b, c])).toEqual([c]);
    expect(ready([{ ...b, loanId: "3" }])).toHaveLength(1);
  });

  it("drops a broken saved list instead of guessing", () => {
    expect(load("{oops")).toEqual([]);
    expect(
      load('[{"type":"x","date":"2026-12-11"},{"type":"once","date":"2026-12-11"}]'),
    ).toHaveLength(1);
  });

  it("puts the set's effect into words", () => {
    expect(verdict(ideas(m(), m({ firstNegative: "2027-02-10", minBalance: -50 })), 90, f)[0]).toBe(
      "С этими решениями деньги закончатся примерно 2027-02-10, а без них хватает на весь срок.",
    );
    expect(verdict(ideas(m({ firstNegative: "2027-02-10" }), m()), 90, f)[0]).toBe(
      "Эти решения убирают уход в минус: без них деньги закончились бы примерно 2027-02-10.",
    );
    expect(
      verdict(
        ideas(m({ firstNegative: "2027-02-10" }), m({ firstNegative: "2027-02-01" })),
        90,
        f,
      )[0],
    ).toBe("Минус наступит раньше: примерно 2027-02-01 вместо 2027-02-10.");
    const r = rows(ideas(m(), m({ endBalance: 400, dti: 0.1, pShortfall: 0.3 })), f);
    expect(r.find((x) => x.label === "Остаток в конце срока")?.better).toBe(false);
    expect(r.find((x) => x.label === "Кредиты от дохода")?.better).toBe(true);
    expect(r.find((x) => x.label === "Шанс уйти в минус")?.better).toBe(false);
    expect(r.find((x) => x.label === "Индекс устойчивости")?.better).toBeNull();
  });

  it("names each decision's share and a repayment's effect on its loan", () => {
    expect(
      shareLine({ index: 0, without: m(), endDelta: -400, minDelta: -100, pDelta: 0.2 }, f),
    ).toBe(
      "Вклад этой идеи: к концу срока −400 ₸, в самой низкой точке −100 ₸, шанс минуса +20 п. п.",
    );
    const l = {
      index: 0,
      loanId: "1",
      name: "Кредит",
      paid: 300,
      leftAt: 1000,
      paymentBefore: 50,
      paymentAfter: 50,
      monthsBefore: 25,
      monthsAfter: 17,
      interestSaved: 90,
    };
    expect(loanLine(l, f)).toBe(
      "«Кредит» закроется на 8 мес. раньше: через 17 мес. вместо 25, проценты меньше примерно на 90 ₸.",
    );
    expect(loanLine({ ...l, paymentAfter: 35, monthsAfter: 25 }, f)).toBe(
      "Платёж по «Кредит» станет 35 ₸ вместо 50 ₸, проценты меньше примерно на 90 ₸.",
    );
    expect(loanLine({ ...l, monthsAfter: 0, paymentAfter: 0 }, f)).toBe(
      "«Кредит» закроется полностью: уйдёт 300 ₸, проценты меньше примерно на 90 ₸.",
    );
  });
});
