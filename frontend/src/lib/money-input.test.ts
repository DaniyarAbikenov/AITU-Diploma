import { describe, expect, it } from "vitest";
import { caretIn, cleanAmount, formatAmount, toRaw } from "./money-input";

const whole = { decimals: 0, negative: false };
const cents = { decimals: 2, negative: true };

describe("amount input", () => {
  it("shows 3000000 as 3 000 000 and keeps the number plain", () => {
    expect(formatAmount("3000000")).toBe("3 000 000");
    expect(formatAmount("999")).toBe("999");
    expect(formatAmount("1000")).toBe("1 000");
    expect(formatAmount("")).toBe("");
    expect(cleanAmount("3 000 000", whole)).toBe("3000000");
  });
  it("drops letters, extra signs and leading zeros", () => {
    expect(cleanAmount("12ab3", whole)).toBe("123");
    expect(cleanAmount("0050", whole)).toBe("50");
    expect(cleanAmount("-5", whole)).toBe("5");
    expect(cleanAmount("1-2", cents)).toBe("12");
  });
  it("reads a comma or a dot as the separator and cuts the fraction", () => {
    expect(cleanAmount("1 234,567", cents)).toBe("1234.56");
    expect(cleanAmount("1.2.3", cents)).toBe("1.23");
    expect(cleanAmount("1,5", whole)).toBe("15");
    expect(formatAmount("1234.5")).toBe("1 234,5");
    expect(formatAmount("-1234.")).toBe("-1 234,");
    expect(cleanAmount("0,5", cents)).toBe("0.5");
  });
  it("keeps the caret after the same typed digits", () => {
    // "1 234" + a typed 5 at the end → "12 345", the caret stays at the end
    expect(caretIn("12 345", 5)).toBe(6);
    // a digit typed in the middle of "1 234" (after "1 2"): 2 digits before → after "12"
    expect(caretIn("12 034", 2)).toBe(2);
    expect(caretIn("12 034", 3)).toBe(4);
    expect(caretIn("12 034", 0)).toBe(0);
  });
  it("turns numbers and strings into the raw value", () => {
    expect(toRaw(3000000)).toBe("3000000");
    expect(toRaw("3 000,5")).toBe("3000.5");
    expect(toRaw(null)).toBe("");
    expect(toRaw("abc")).toBe("");
  });
});
