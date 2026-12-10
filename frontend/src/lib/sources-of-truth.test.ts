import { describe, expect, it } from "vitest";
import { monthTotals } from "./navigator-live";

/** Sources of truth (docs/architecture/sources-of-truth.md): the server (services/analytics.py) owns the income and
 * spending of a month. Until the screens read it from the API (plan step 8), the client copy must follow the same
 * rules. `it.fails` marks a rule the copy still breaks: when the copy is removed or fixed the test turns red, and the
 * marker goes. */
const base = {
  currency: "KZT" as const,
  merchant: "x",
  categoryId: "food",
  accountId: "a",
  needsReview: false,
  date: "2026-11-01",
};

describe("month totals follow the server's rules", () => {
  it("own transfers are neither income nor spending", () => {
    const t = monthTotals([
      { ...base, id: "1", amount: 200_000, kind: "income_salary" },
      { ...base, id: "2", amount: -50_000, kind: "transfer_own" },
      { ...base, id: "3", amount: 50_000, kind: "transfer_own" },
    ]);
    expect([t.income, t.expense]).toEqual([200_000, 0]);
  });

  // plan step 8: the client decides by the sign; the server lets the type the user set win (a refund lowers spending)
  it.fails("an incoming amount the user marked as an expense is a refund, not income", () => {
    const t = monthTotals([
      { ...base, id: "1", amount: -10_000, kind: "expense" },
      { ...base, id: "2", amount: 3_000, kind: "expense" },
    ]);
    expect([t.income, t.expense]).toEqual([0, 7_000]);
  });
});
