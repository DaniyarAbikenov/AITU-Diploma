import { describe, expect, it } from "vitest";
import { reserveStep } from "./reserve-step";

describe("reserve step", () => {
  it("is the price of three days of essential expenses, rounded up to a thousand", () => {
    expect(reserveStep(300_000)).toBe(30_000);
    expect(reserveStep(305_000)).toBe(31_000);
    expect(reserveStep(null)).toBeNull();
    expect(reserveStep(0)).toBeNull();
  });
});
