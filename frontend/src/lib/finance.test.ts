import { describe, expect, it } from "vitest";
import { monthlyPayment, scoreStatus } from "./finance";

describe("finance rules", () => {
  it("0% installment splits price evenly", () => expect(monthlyPayment(450000, 12, 0)).toBe(37500));
  it("annuity with interest costs more than even split", () =>
    expect(monthlyPayment(1200000, 12, 0.2)).toBe(111161));
  it("score 62 is warn", () => expect(scoreStatus(62)).toBe("warn"));
});
