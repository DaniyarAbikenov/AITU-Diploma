/** The mock server (api/mock-money.ts) counts like the real one; these were the client snapshot's tests. */
import { describe, expect, it } from "vitest";
import type { Account, User } from "./types";
import { mockMoney, mockTotals } from "./mock-money";

const me: User = {
  id: "1",
  email: "t@example.com",
  name: "Тест",
  city: "Алматы",
  currency: "KZT",
  essentialExpenses: null,
};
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

/** The mock server's money of the accounts and its limit, shaped like the old client snapshot the tests describe. */
function snap(input: {
  today: string;
  me: User;
  accounts: Account[];
  obligations: Parameters<typeof mockMoney>[0]["obligations"];
  incomes: Parameters<typeof mockMoney>[0]["incomes"];
  goals?: Parameters<typeof mockMoney>[0]["goals"];
}) {
  const r = mockMoney({ ...input, essentialExpenses: input.me.essentialExpenses });
  return {
    ...r.accounts,
    liquid: r.liquid,
    sts: r.sts,
    needsAttention: input.accounts.filter(
      (a) =>
        !a.confirmed ||
        !a.kind ||
        a.balanceKnown === false ||
        (a.currency !== "KZT" && a.currentBalanceKzt == null && a.balanceKzt == null),
    ),
    unlocks: input.accounts
      .filter((a) => (a.frozenKzt ?? 0) > 0)
      .map((a) => ({ date: a.frozenUntil!, amount: a.frozenKzt!, name: a.name })),
  };
}

describe("mock /money-plan accounts", () => {
  it("does not compute anything from unconfirmed or unknown accounts (empty is not zero)", () => {
    const s = snap({
      today: "2026-11-28",
      me,
      accounts: [
        acc({ confirmed: false }),
        acc({ id: "b", balanceKnown: false }),
        acc({ id: "c", kind: null }),
      ],
      obligations: [],
      incomes: [],
    });
    expect(s.liquid).toBeNull();
    expect(s.sts).toBeNull();
    expect(s.total).toBeNull();
    expect(s.needsAttention).toHaveLength(3);
  });
  it("counts a free deposit in the spendable pool, not a savings one or a goal's deposit", () => {
    const s = snap({
      today: "2026-11-28",
      me,
      accounts: [
        acc({ id: "cur", balance: 200_000 }),
        acc({ id: "free", name: "Депозит", kind: "deposit", balance: 100_000 }),
        acc({ id: "box", name: "Накопления", kind: "deposit", balance: 300_000 }),
        acc({ id: "sav", name: "Копилка", kind: "savings", balance: 70_000 }),
        acc({ id: "card", kind: "current", balance: 50_000 }),
      ],
      obligations: [],
      incomes: [],
      // a goal on the current card does not take it out of the pool: only savings and deposits are goal money
      goals: [{ accountId: "box" }, { accountId: "card" }, { accountId: null }],
    });
    expect(s.liquid).toBe(200_000 + 100_000 + 50_000);
    expect(s.total).toBe(720_000);
    expect(s.savings).toBe(470_000);
    expect(s.onGoalAccounts).toBe(300_000);
  });
  it("uses current and cash accounts for Safe-to-Spend and savings for the reserve", () => {
    const s = snap({
      today: "2026-11-21",
      me: { ...me, essentialExpenses: 300_000 },
      accounts: [
        acc({ balance: 60_000 }),
        acc({ id: "cash", kind: "cash", balance: 40_000 }),
        acc({ id: "s", kind: "savings", balance: 500_000 }),
      ],
      obligations: [
        { id: "o1", name: "Аренда", kind: "rent", amount: 90_000, dayOfMonth: 22, confirmed: true },
        {
          id: "o2",
          name: "Не подтверждено",
          kind: "credit",
          amount: 50_000,
          dayOfMonth: 23,
          confirmed: false,
        },
        {
          id: "o3",
          name: "Отклонено",
          kind: "utility",
          amount: 50_000,
          dayOfMonth: 23,
          confirmed: false,
          rejected: true,
        },
      ],
      incomes: [{ id: "i", name: "Зарплата", amount: 300_000, dayOfMonth: 1, confirmed: true }],
    });
    expect(s.liquid).toBe(100_000);
    expect(s.sts).toMatchObject({ days: 10, safeDaily: 1_000, committed: 90_000 });
    expect(s.reserveDays).toBe(50);
  });
  it("reserve days stay unknown while mandatory expenses are not provided", () => {
    const s = snap({
      today: "2026-11-21",
      me,
      accounts: [acc({ kind: "savings" })],
      obligations: [],
      incomes: [],
    });
    expect(s.savings).toBe(100_000);
    expect(s.reserveDays).toBeNull();
  });
});

describe("mock /transactions/totals and money", () => {
  it("own transfers are neither income nor expense", () => {
    const base = {
      currency: "KZT" as const,
      merchant: "x",
      categoryId: "other",
      accountId: "a",
      needsReview: false,
      date: "2026-11-01",
    };
    expect(
      mockTotals([
        { ...base, id: "1", amount: 300_000, kind: "income_salary" },
        { ...base, id: "2", amount: -100_000, kind: "transfer_own" },
        { ...base, id: "3", amount: -5_000, kind: "transfer_third_party" },
        { ...base, id: "4", amount: -2_000, internal: true },
      ]),
    ).toEqual({ income: 300_000, expense: 5_000, own: 102_000, unconverted: 0 });
  });
  it("foreign-currency operations are converted to tenge or reported as unconverted", () => {
    const base = {
      merchant: "x",
      categoryId: "other",
      accountId: "a",
      needsReview: false,
      date: "2026-11-01",
    };
    const rows = [
      { ...base, id: "1", amount: -10, currency: "USD" },
      { ...base, id: "2", amount: -1000, currency: "KZT" },
      { ...base, id: "3", amount: -5, currency: "GBP" },
    ];
    expect(mockTotals(rows, { USD: 470 })).toMatchObject({ expense: 5_700, unconverted: 1 });
  });
  it("a USD account counts in tenge only through its official rate", () => {
    const usd = acc({
      id: "u",
      currency: "USD",
      balance: 1000,
      kind: "savings",
      balanceKzt: 470_000,
      currentBalanceKzt: 470_000,
    });
    const s = snap({
      today: "2026-11-21",
      me: { ...me, essentialExpenses: 300_000 },
      accounts: [acc({}), usd],
      obligations: [],
      incomes: [],
    });
    expect(s.total).toBe(570_000);
    expect(s.savings).toBe(470_000);
    const noRate = snap({
      today: "2026-11-21",
      me,
      accounts: [acc({ id: "u", currency: "USD", balance: 1000 })],
      obligations: [],
      incomes: [],
    });
    expect(noRate.total).toBeNull();
    expect(noRate.needsAttention).toHaveLength(1);
  });
  it("frozen deposit money is capital but not liquid money or reserve until it unlocks", () => {
    const dep = acc({
      id: "d",
      kind: "deposit",
      balance: 500_000,
      frozenUntil: "2027-03-01",
      frozenKzt: 500_000,
      availableKzt: 0,
      earlyWithdrawal: "lose_interest",
    });
    const s = snap({
      today: "2026-11-21",
      me: { ...me, essentialExpenses: 300_000 },
      accounts: [acc({}), dep],
      obligations: [],
      incomes: [],
    });
    expect(s.total).toBe(600_000);
    expect(s.liquid).toBe(100_000);
    expect(s.savings).toBe(0);
    expect(s.reserveDays).toBe(0);
    expect(s.frozen).toBe(500_000);
    expect(s.unlocks).toEqual([{ date: "2027-03-01", amount: 500_000, name: "Kaspi Gold" }]);
    expect(s.reserveDaysWithEarly).toBe(50); // reference line only
    const open = acc({
      id: "d",
      kind: "deposit",
      balance: 500_000,
      frozenUntil: "2026-11-01",
      frozenKzt: 0,
      availableKzt: 500_000,
    });
    const after = snap({
      today: "2026-11-21",
      me: { ...me, essentialExpenses: 300_000 },
      accounts: [open],
      obligations: [],
      incomes: [],
    });
    expect(after.savings).toBe(500_000);
    expect(after.frozen).toBe(0);
  });
});

describe("payments linked by masks", () => {
  it("does not deduct what is already paid this month", () => {
    const base = {
      today: "2026-10-20",
      me: { id: "1" } as never,
      accounts: [
        {
          id: "a",
          bank: "K",
          name: "G",
          balance: 100000,
          currency: "KZT",
          kind: "current",
          confirmed: true,
          balanceKnown: true,
        },
      ] as never,
      incomes: [],
    };
    const ob = {
      id: "o",
      name: "Интернет",
      kind: "utility",
      amount: 8000,
      dayOfMonth: 25,
      confirmed: true,
    } as const;
    const committed = (leftByMonth?: Record<string, number>) =>
      snap({ ...base, obligations: [{ ...ob, leftByMonth }] }).sts;
    expect(committed()?.committed).toBe(8000);
    expect(committed({ "2026-10": 5000 })?.committed).toBe(5000);
    expect(committed({ "2026-10": 0 })?.payments).toEqual([]);
  });
});
