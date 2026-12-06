import { describe, expect, it } from "vitest";
import type { Account } from "@/api/types";
import { dataFreshness } from "./data-freshness";

const acc = (balanceAsOf: string | null, over: Partial<Account> = {}): Account =>
  ({
    id: "a",
    bank: "Kaspi",
    name: "Gold",
    currency: "KZT",
    balance: 1000,
    kind: "current",
    confirmed: true,
    balanceKnown: balanceAsOf !== null,
    balanceAsOf,
    ...over,
  }) as Account;

describe("dataFreshness", () => {
  it("is fresh when every counted account is known up to yesterday or today", () => {
    expect(dataFreshness([acc("2026-12-05"), acc("2026-12-06")], "2026-12-06")).toEqual({
      stale: false,
      through: "2026-12-05",
    });
  });
  it("is stale when the oldest account is older than a day, and reports that date", () => {
    expect(dataFreshness([acc("2026-12-06"), acc("2026-12-03")], "2026-12-06")).toEqual({
      stale: true,
      through: "2026-12-03",
    });
  });
  it("ignores accounts that are not in the calculation", () => {
    expect(
      dataFreshness([acc("2026-12-06"), acc("2026-11-01", { confirmed: false })], "2026-12-06")
        .stale,
    ).toBe(false);
  });
  it("is stale without any usable account or without a date", () => {
    expect(dataFreshness([], "2026-12-06")).toEqual({ stale: true, through: null });
    expect(dataFreshness([acc(null, { balanceKnown: true })], "2026-12-06").stale).toBe(true);
  });
});
