import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { MoneyPlan } from "@/shared/api/types";
import { FreeFact } from "@/widgets/hero";

type Plan = NonNullable<MoneyPlan["plan"]>;
const data = { liquid: 27_232.8, protected: 0, liquidForeign: 0 } as unknown as MoneyPlan;
const plan = (over: Partial<Plan>) =>
  ({
    days: 22,
    until: "2027-01-19",
    horizon: "income",
    committed: 110_522.4,
    needs: 101_640,
    freeDaily: 4_457,
    incoming: [],
    tightDay: 0,
    tightLeft: 0,
    tightPayments: 0,
    tightNeeds: 0,
    tightIncome: 0,
    ...over,
  }) as Plan;

describe("FreeFact", () => {
  it("divides the money of the tightest day, not the whole term, and says the income is not received", () => {
    render(
      <FreeFact
        data={data}
        p={plan({
          incoming: [{ date: "2026-12-31", amount: 400_000 }],
          tightDay: 3,
          tightLeft: 13_372.8,
          tightPayments: 0,
          tightNeeds: 13_860,
        })}
      />,
    );
    const text = (document.body.textContent ?? "").replace(/\s/g, " ");
    expect(text).toContain("В остальные дни срока денег не меньше");
    expect(text).toMatch(/13\s860/);
    expect(text).toMatch(/13\s372,8/);
    expect(text).toContain("3 дня");
    expect(text).not.toMatch(/−184\s929/);
    expect(text).not.toMatch(/110\s522/);
    expect(text).toContain("ещё не получен");
  });

  it("uses the whole term when its last day is the tightest, and has no income note without income", () => {
    render(
      <FreeFact
        data={data}
        p={plan({ tightDay: 22, tightLeft: 98_054, tightPayments: 110_522.4, tightNeeds: 101_640 })}
      />,
    );
    const text = document.body.textContent ?? "";
    expect(text).not.toContain("ещё не получен");
    expect(text).not.toContain("Остальные дни");
  });
});
