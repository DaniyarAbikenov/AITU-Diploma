import { describe, expect, it } from "vitest";
import type { IncomeSource, Obligation } from "@/shared/api/types";
import { incomeShares, obligationShares } from "./plan-shares";

const ob = (p: Partial<Obligation>) =>
  ({
    id: "1",
    name: "x",
    kind: "rent",
    amount: 100,
    dayOfMonth: 1,
    confirmed: true,
    ...p,
  }) as Obligation;
const inc = (p: Partial<IncomeSource>) =>
  ({
    id: "1",
    name: "Зарплата",
    amount: 300,
    dayOfMonth: 5,
    confirmed: true,
    ...p,
  }) as IncomeSource;

describe("obligationShares", () => {
  it("groups by kind, skips rejected, unconfirmed and ended", () => {
    const rows = obligationShares(
      [
        ob({ id: "a", kind: "rent", amount: 300 }),
        ob({ id: "b", kind: "credit", amount: 100 }),
        ob({ id: "c", kind: "credit", amount: 100 }),
        ob({ id: "d", rejected: true }),
        ob({ id: "e", confirmed: false }),
        ob({ id: "f", endsAt: "2026-01" }),
      ],
      "2026-12",
      { rent: "Аренда", credit: "Кредит" },
    );
    expect(rows.map((r) => [r.label, r.amount])).toEqual([
      ["Аренда", 300],
      ["Кредит", 200],
    ]);
    expect(rows[0].part).toBeCloseTo(0.6);
  });
  it("is empty without payments", () => expect(obligationShares([], "2026-12", {})).toEqual([]));
});

describe("incomeShares", () => {
  it("uses the lower bound and the season", () => {
    const rows = incomeShares(
      [
        inc({ amountMin: 200 }),
        inc({ id: "2", name: "Аренда", amount: 100, season: [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0] }),
      ],
      "2026-12",
    );
    expect(rows).toHaveLength(1);
    expect(rows[0].amount).toBe(200);
  });
});
