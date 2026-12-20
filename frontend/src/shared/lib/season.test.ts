import { describe, expect, it } from "vitest";
import { amountsOf, heating, offMonths, seasonOf } from "./season";

describe("seasonal amounts", () => {
  it("turns the amounts of the months into multipliers and back", () => {
    const amounts = Array.from({ length: 12 }, (_, i) => (i === 0 ? "41000" : ""));
    const season = seasonOf(amounts, 20_000)!;
    expect(season[0]).toBeCloseTo(2.05);
    expect(season[1]).toBe(1);
    expect(amountsOf(season, 20_000)[0]).toBe("41000");
    expect(heating(20_000)[0]).toBe("28000");
  });
  it("is nothing when every month is the usual one", () => {
    expect(seasonOf(Array(12).fill(""), 20_000)).toBeNull();
    expect(seasonOf(Array(12).fill("20000"), 20_000)).toBeNull();
    expect(seasonOf(Array(12).fill("1"), 0)).toBeNull();
  });
  it("names the months without money", () => {
    expect(offMonths([1, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1])).toHaveLength(2);
  });
});
