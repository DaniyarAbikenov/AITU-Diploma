import { describe, expect, it } from "vitest";
import { mockTotals } from "@/shared/api/mock-money";

/** Sources of truth (docs/architecture/sources-of-truth.md): the server (services/analytics.py) owns the income and
 * spending of a month, and since step 8 the screens read them from GET /transactions/totals. The mock server that
 * stands in for it in tests and the mock mode follows the same rules; backend/tests/test_sources_of_truth.py checks
 * that the working screens keep no copy of the formulas. */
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
    const t = mockTotals([
      { ...base, id: "1", amount: 200_000, kind: "income_salary" },
      { ...base, id: "2", amount: -50_000, kind: "transfer_own" },
      { ...base, id: "3", amount: 50_000, kind: "transfer_own" },
    ]);
    expect([t.income, t.expense, t.own]).toEqual([200_000, 0, 50_000]);
  });

  it("an incoming amount the user marked as an expense is a refund, not income", () => {
    const t = mockTotals([
      { ...base, id: "1", amount: -10_000, kind: "expense" },
      { ...base, id: "2", amount: 3_000, kind: "expense" },
    ]);
    expect([t.income, t.expense]).toEqual([0, 7_000]);
  });
});
