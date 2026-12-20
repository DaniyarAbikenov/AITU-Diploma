import { describe, expect, it } from "vitest";
import { chancePercent, lateLimit } from "./limit-chance";

const odds = { chance: 0.874, delaysKnown: true, delaysVary: true, limitDaily: 40000 };
describe("chancePercent", () => {
  it("shows the share in the normal mode with known, varying payouts", () => {
    expect(chancePercent(odds, "normal", "income")).toBe(87);
  });
  it("hides it otherwise", () => {
    expect(chancePercent(odds, "needs", "income")).toBeNull();
    expect(chancePercent(odds, "survival", "income")).toBeNull();
    expect(chancePercent(odds, "normal", "fixed")).toBeNull();
    expect(chancePercent({ ...odds, delaysKnown: false }, "normal", "income")).toBeNull();
    expect(chancePercent({ ...odds, delaysVary: false }, "normal", "income")).toBeNull();
    expect(chancePercent(null, "normal", "income")).toBeNull();
  });
  it("never claims a certainty", () => {
    expect(chancePercent({ ...odds, chance: 1 }, "normal", "income")).toBe(99);
    expect(chancePercent({ ...odds, chance: 0 }, "normal", "income")).toBe(1);
  });
});
describe("lateLimit", () => {
  it("is the lower limit when the payout may be late", () => {
    expect(lateLimit(odds, 60000, "normal", "income")).toBe(40000);
  });
  it("is hidden when it is not lower or the line is hidden", () => {
    expect(lateLimit(odds, 40000, "normal", "income")).toBeNull();
    expect(lateLimit({ ...odds, delaysVary: false }, 60000, "normal", "income")).toBeNull();
  });
});
