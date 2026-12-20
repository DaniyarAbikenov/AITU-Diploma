import { describe, expect, it } from "vitest";
import { isAnchor, parentAnchor } from "@/shared/lib/nav-target";
import { repaidShare } from "@/features/loan/LoanDialog";

describe("loan window", () => {
  it("counts the repaid share of the amount borrowed", () => {
    expect(repaidShare({ principal: 1000, debtLeft: 250 })).toBe(0.75);
    expect(repaidShare({ principal: 1000, debtLeft: 2000 })).toBe(0);
    expect(repaidShare({ principal: null, debtLeft: 250 })).toBeNull();
    expect(repaidShare({ principal: 1000, debtLeft: null })).toBeNull();
  });
  it("has an address of its own that falls back to the loans block", () => {
    expect(isAnchor("loan-12")).toBe(true);
    expect(parentAnchor("loan-12")).toBe("loans");
  });
});
