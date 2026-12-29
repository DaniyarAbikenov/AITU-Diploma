import { describe, expect, it } from "vitest";
import type { IncomeSource, MoneyPlan } from "@/shared/api/types";
import { incomeStatus } from "@/entities/income";

const plan = {
  days: 14,
  until: "2026-12-14",
  horizon: "income" as const,
  committed: 305_190,
  needs: 42_000,
  safeDaily: 0,
  limitDaily: 0,
  freeDaily: 0,
  incoming: [],
  tightDay: 0,
  tightLeft: 0,
  tightPayments: 0,
  tightNeeds: 0,
  tightIncome: 0,
  deficit: 107_190,
  mode: "needs" as const,
  needsDaily: 0,
  needsSource: "stated" as const,
  deficitDate: null,
  runwayDays: null,
  paymentsCover: 0,
  paymentOrder: [],
  tags: [],
  message: null,
};
const data = (expected: MoneyPlan["expected"]) =>
  ({ asOf: "2026-12-01", plan, expected }) as unknown as MoneyPlan;
const income = (id: string, dayOfMonth: number, confirmed: boolean): IncomeSource => ({
  id,
  name: "Зарплата",
  amount: 620_000,
  dayOfMonth,
  confirmed,
});
const salary = {
  type: "regular" as const,
  id: "1",
  name: "Зарплата",
  date: "2026-12-05",
  amount: 620_000,
};

describe("wording of a shortage while income is not confirmed", () => {
  it("is neutral with a confirm button when the expected money covers it", () => {
    const s = incomeStatus(data({ deficit: 0, items: [salary] }), plan, [income("1", 5, false)]);
    expect(s.alert).toBeUndefined();
    expect(s.notice?.title).toBe("Плановый доход не подтверждён");
    expect(s.action).toBe("confirm");
  });
  it("asks about a fixed payout that is due and not on the accounts yet", () => {
    const due = { ...salary, type: "due" as const, date: "2026-12-01" };
    const s = incomeStatus(data({ deficit: 0, items: [due] }), plan, [income("1", 1, true)]);
    expect(s.alert).toBeUndefined();
    expect(s.notice?.title).toBe("Ждём выплату");
    expect(s.action).toBe("receive");
  });
  it("stays red when even the expected money is not enough", () => {
    const s = incomeStatus(data({ deficit: 7_000, items: [salary] }), plan, [
      income("1", 5, false),
    ]);
    expect(s.alert).toMatch(/7\s000 ₸.*даже с ожидаемым доходом/);
    expect(s.action).toBe("confirm");
  });
  it("says that a fixed payout comes too late and offers nothing to confirm", () => {
    const s = incomeStatus(data({ deficit: 107_190, items: [] }), plan, [income("2", 15, true)]);
    expect(s.alert).toMatch(/Зафиксированная выплата 15 декабря придёт позже/);
    expect(s.notice).toBeUndefined();
    expect(s.action).toBeUndefined();
  });
  it("offers to enter a payout when there is none at all", () => {
    const month = { ...plan, horizon: "fixed" as const, until: "2026-12-31" };
    expect(incomeStatus(data({ deficit: 107_190, items: [] }), month, []).action).toBe("add");
  });
  it("sends a covering one-off planned income to the dates: there is nothing to confirm", () => {
    const s = incomeStatus(data({ deficit: 0, items: [{ ...salary, type: "planned" }] }), plan, [
      income("2", 15, true),
    ]);
    expect(s.notice?.title).toBe("Ожидаемый доход ещё не пришёл");
    expect(s.action).toBe("dates");
  });
});
