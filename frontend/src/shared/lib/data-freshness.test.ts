import { describe, expect, it } from "vitest";
import type { Account } from "@/shared/api/types";
import { dataFreshness, remindSnoozed, snoozeReminder, staleBalances } from "./data-freshness";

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

describe("staleBalances", () => {
  it("lists accounts older than three days or without a date, the oldest first", () => {
    const list = staleBalances(
      [
        acc("2026-12-04", { id: "a" }),
        acc("2026-12-01", { id: "b" }),
        acc(null, { id: "c" }),
        acc("2026-12-02", { id: "d" }),
      ],
      "2026-12-06",
    );
    expect(list.map((x) => x.account.id)).toEqual(["c", "b", "d"]);
    expect(list[1].daysOld).toBe(5);
  });
  it("keeps quiet for fresh data, deposits and accounts the user has not confirmed", () => {
    expect(staleBalances([acc("2026-12-03")], "2026-12-06")).toEqual([]);
    expect(staleBalances([acc("2026-11-01", { kind: "deposit" })], "2026-12-06")).toEqual([]);
    expect(staleBalances([acc("2026-11-01", { confirmed: false })], "2026-12-06")).toEqual([]);
  });
});

describe("snooze", () => {
  it("hides the nudge for the rest of the day only", () => {
    expect(remindSnoozed("u1", "2026-12-06")).toBe(false);
    snoozeReminder("u1", "2026-12-06");
    expect(remindSnoozed("u1", "2026-12-06")).toBe(true);
    expect(remindSnoozed("u1", "2026-12-07")).toBe(false);
    expect(remindSnoozed("u2", "2026-12-06")).toBe(false);
  });
});
