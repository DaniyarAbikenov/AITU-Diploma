import { describe, expect, it } from "vitest";
import { nextLevel, percentText, quickSums, ticketChips } from "./subcategories";

const chip = (id: string, typical: number | null = 1500) => ({
  id,
  label: id,
  emoji: "•",
  custom: false,
  level: 0,
  ticket: null,
  typical,
  hint: null,
});

describe("subcategory words and steps", () => {
  it("cycles a chip and keeps one star", () => {
    let levels = nextLevel({}, "a");
    expect(levels).toEqual({ a: 1 });
    levels = nextLevel(levels, "a");
    expect(levels).toEqual({ a: 2 });
    levels = nextLevel(nextLevel(levels, "b"), "b");
    expect(levels).toEqual({ a: 1, b: 2 });
    expect(nextLevel(levels, "b").b).toBe(0);
  });
  it("shows a tilde and a range for an estimate, a plain share for a fact", () => {
    expect(percentText({ share: 0.623, low: 0.6, high: 0.65, source: "data" })).toBe("62%");
    expect(percentText({ share: 0.47, low: 0.41, high: 0.53, source: "answers" })).toBe("~40–55%");
    expect(percentText({ share: 0.1, low: 0.1, high: 0.1, source: "typical" })).toBe("~10%");
  });
  it("asks about two priced lines, the starred one first", () => {
    const chips = [chip("a"), chip("b"), chip("c", null), chip("d")];
    expect(ticketChips(chips, { a: 1, b: 2, c: 2, d: 1 }).map((c) => c.id)).toEqual(["b", "a"]);
    expect(quickSums(chip("a"))).toEqual([1100, 1500, 2100]);
    expect(quickSums(chip("c", null))).toEqual([]);
  });
});
