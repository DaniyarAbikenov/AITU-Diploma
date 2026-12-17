import { describe, expect, it } from "vitest";
import { cardFigure, lastClosedMonth, monthGenitive, storyMonthFor } from "./month-story";

describe("month story helpers", () => {
  it("finds the last completed month", () => {
    expect(lastClosedMonth("2026-10-20")).toBe("2026-09");
    expect(lastClosedMonth("2026-01-03")).toBe("2025-12");
  });
  it("the button opens the chosen month only when it is over", () => {
    expect(storyMonthFor("2026-08", "2026-10-20")).toBe("2026-08");
    expect(storyMonthFor("2026-10", "2026-10-20")).toBe("2026-09");
    expect(storyMonthFor(null, "2026-10-20")).toBe("2026-09");
  });
  it("names the month and formats the figure", () => {
    expect(monthGenitive("2026-09")).toBe("сентября");
    expect(cardFigure({ value: -12000, unit: "₸" })).toContain("₸");
    expect(cardFigure({ value: 12, unit: "%" })).toBe("+12%");
    expect(cardFigure({ value: null, unit: null })).toBeNull();
  });
});
