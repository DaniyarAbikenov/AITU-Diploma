import { describe, expect, it } from "vitest";
import type { Account, MoneyPlan } from "@/shared/api/types";
import { convert, liveSnapshot, monthRange, recentMonths } from "./navigator-live";

const acc = (p: Partial<Account>): Account => ({
  id: "a",
  bank: "Kaspi Bank",
  name: "Kaspi Gold",
  currency: "KZT",
  balance: 100_000,
  kind: "current",
  confirmed: true,
  balanceKnown: true,
  ...p,
});
const money = {
  liquid: 100_000,
  accounts: {
    savings: 0,
    total: 600_000,
    onGoalAccounts: 0,
    frozen: 500_000,
    reserveDays: 0,
    reserveDaysWithEarly: 50,
  },
} as MoneyPlan;

describe("liveSnapshot", () => {
  it("shows the server's money as it is, adding nothing up", () => {
    const s = liveSnapshot({
      accounts: [acc({ balance: 999 })],
      obligations: [],
      incomes: [],
      money,
    });
    expect([s.liquid, s.total, s.savings, s.frozen, s.reserveDays, s.reserveDaysWithEarly]).toEqual(
      [100_000, 600_000, 0, 500_000, 0, 50],
    );
  });
  it("knows nothing while the server has not answered (empty is not zero)", () => {
    const s = liveSnapshot({ accounts: [acc({})], obligations: [], incomes: [] });
    // a «накопительный» account unlocks like a deposit does
    const later = liveSnapshot({
      accounts: [
        acc({
          kind: "savings",
          balance: 1_000_000,
          currentBalance: 1_000_000,
          currentBalanceKzt: 1_000_000,
          frozenUntil: "2027-03-01",
          frozenAmount: 600_000,
          frozenKzt: 600_000,
          availableBalance: 400_000,
        }),
      ],
      obligations: [],
      incomes: [],
    });
    expect(later.unlocks).toEqual([
      expect.objectContaining({ date: "2027-03-01", amount: 600_000 }),
    ]);
    expect([s.liquid, s.total, s.savings, s.reserveDays]).toEqual([null, null, null, null]);
    expect(s.usable).toHaveLength(1);
  });
  it("lists the accounts that need attention and the dates frozen money unlocks", () => {
    const s = liveSnapshot({
      accounts: [
        acc({ confirmed: false }),
        acc({ id: "b", balanceKnown: false }),
        acc({ id: "c", kind: null }),
        acc({ id: "u", currency: "USD", balance: 1000 }),
        acc({
          id: "d",
          kind: "deposit",
          frozenUntil: "2027-03-01",
          frozenKzt: 500_000,
          currentBalanceKzt: 500_000,
        }),
      ],
      obligations: [],
      incomes: [],
      money,
    });
    expect(s.needsAttention).toHaveLength(4);
    expect(s.unlocks).toEqual([{ date: "2027-03-01", amount: 500_000, name: "Kaspi Gold" }]);
  });
});

describe("helpers", () => {
  it("converts through tenge", () => {
    expect(convert(100, "USD", "KZT", { USD: 470 })).toBe(47_000);
    expect(convert(47_000, "KZT", "EUR", { EUR: 470 })).toBe(100);
    expect(convert(1, "GBP", "KZT", {})).toBeNull();
  });
  it("month ranges and the list of recent months", () => {
    expect(monthRange("2026-02")).toEqual({ from: "2026-02-01", to: "2026-02-28" });
    expect(recentMonths("2026-01-10", 3)).toEqual(["2026-01", "2025-12", "2025-11"]);
  });
});
