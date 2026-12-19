import { describe, expect, it } from "vitest";
import { chancePercent } from "./limit-chance";

const odds = { chance: 0.874, delaysKnown: true };
describe("chancePercent", () => {
  it("shows the share in the normal mode with known payouts", () => {
    expect(chancePercent(odds, "normal", "income")).toBe(87);
  });
  it("hides it outside the normal mode, with no payout ahead or with unknown delays", () => {
    expect(chancePercent(odds, "needs", "income")).toBeNull();
    expect(chancePercent(odds, "survival", "income")).toBeNull();
    expect(chancePercent(odds, "normal", "fixed")).toBeNull();
    expect(chancePercent({ ...odds, delaysKnown: false }, "normal", "income")).toBeNull();
    expect(chancePercent(null, "normal", "income")).toBeNull();
  });
  it("never claims a certainty", () => {
    expect(chancePercent({ chance: 1, delaysKnown: true }, "normal", "income")).toBe(99);
    expect(chancePercent({ chance: 0, delaysKnown: true }, "normal", "income")).toBe(1);
  });
});
