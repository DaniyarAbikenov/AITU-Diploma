import { describe, expect, it } from "vitest";
import type { Account } from "@/shared/api/types";
import { forGoal, goalAccountIds, goalAccountOptions, isLiquid } from "./goal-accounts";

const acc = (
  id: string,
  name: string,
  kind: Account["kind"],
  extra: Partial<Account> = {},
): Account => ({
  id,
  bank: "Kaspi",
  name,
  kind,
  currency: "KZT",
  balance: 0,
  ...extra,
});

describe("goalAccountOptions", () => {
  const accounts = [
    acc("1", "Gold", "current"),
    acc("2", "Наличные", "cash"),
    acc("3", "Депозит", "deposit"),
    acc("4", "Копилка", "savings"),
    acc("5", "Доллары", "current", { currency: "USD" }),
  ];

  it("puts deposits and savings first", () => {
    expect(goalAccountOptions(accounts, []).map((o) => o.id)).toEqual(["3", "4", "5", "1", "2"]);
    expect(goalAccountOptions(accounts, [])[2].label).toBe("Kaspi · Доллары (USD)");
  });

  it("marks an account linked to another goal, but not to the goal itself", () => {
    const goals = [{ id: "g1", name: "Квартира", accountId: "3" }];
    expect(goalAccountOptions(accounts, goals)[0].takenBy).toBe("Квартира");
    expect(goalAccountOptions(accounts, goals, "g1")[0].takenBy).toBeNull();
  });
});

describe("what an account is for", () => {
  const linked = goalAccountIds([{ accountId: "3" }, { accountId: "1" }, { accountId: null }]);

  it("a deposit is spendable until a goal is linked to it; a savings account never is", () => {
    expect(isLiquid({ id: "9", kind: "deposit" }, linked)).toBe(true);
    expect(isLiquid({ id: "3", kind: "deposit" }, linked)).toBe(false);
    expect(isLiquid({ id: "4", kind: "savings" }, linked)).toBe(false);
    expect(forGoal({ id: "3", kind: "deposit" }, linked)).toBe(true);
  });

  it("a goal on a current account does not take the card out of the limit", () => {
    expect(isLiquid({ id: "1", kind: "current" }, linked)).toBe(true);
    expect(forGoal({ id: "1", kind: "current" }, linked)).toBe(false);
  });
});
