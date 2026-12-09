import { describe, expect, it } from "vitest";
import type { Account } from "@/api/types";
import { goalAccountOptions } from "./goal-accounts";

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
    acc("5", "Доллары", "current", { currency: "USD", forGoals: true }),
  ];

  it("puts deposits, savings and accounts for goals first", () => {
    expect(goalAccountOptions(accounts, []).map((o) => o.id)).toEqual(["3", "5", "4", "1", "2"]);
    expect(goalAccountOptions(accounts, [])[1].label).toBe("Kaspi · Доллары (USD)");
  });

  it("marks an account linked to another goal, but not to the goal itself", () => {
    const goals = [{ id: "g1", name: "Квартира", accountId: "3" }];
    expect(goalAccountOptions(accounts, goals)[0].takenBy).toBe("Квартира");
    expect(goalAccountOptions(accounts, goals, "g1")[0].takenBy).toBeNull();
  });
});
