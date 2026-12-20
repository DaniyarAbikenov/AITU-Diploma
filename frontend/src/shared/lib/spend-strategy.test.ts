import { describe, expect, it } from "vitest";
import type { SpendPreset, SpendStrategies } from "@/shared/api/types";
import { essentialSwitch, goalLine, months, shownStrategy } from "./spend-strategy";

const preset = (goal: SpendPreset["goal"]): SpendPreset => ({
  id: "save",
  daily: 3_000,
  source: "history",
  capped: false,
  goal,
});
const g = {
  id: "1",
  name: "Ноутбук",
  baseEta: "2027-06",
  eta: "2027-03",
  monthsEarlier: 3,
  extraMonthly: 60_000,
};

describe("spend strategy wording", () => {
  it("shows the pick, else the normal pace", () => {
    const s = { chosen: null } as SpendStrategies;
    expect(shownStrategy(s)).toBe("normal");
    expect(shownStrategy({ ...s, chosen: "save" })).toBe("save");
  });
  it("names the months in Russian", () => {
    expect([1, 2, 5, 11, 21, 22].map(months)).toEqual([
      "1 месяц",
      "2 месяца",
      "5 месяцев",
      "11 месяцев",
      "21 месяц",
      "22 месяца",
    ]);
  });
  it("says how much sooner a goal closes, or that it stays on plan", () => {
    expect(goalLine(preset(g))).toBe("Цель «Ноутбук»: март 2027 — на 3 месяца раньше плана.");
    expect(goalLine(preset({ ...g, eta: "2027-06", monthsEarlier: 0 }))).toBe(
      "Цель «Ноутбук»: июнь 2027, по плану.",
    );
    expect(goalLine(preset({ ...g, baseEta: null, monthsEarlier: null }))).toContain(
      "ежемесячного взноса нет",
    );
    expect(goalLine(preset({ ...g, baseEta: null, eta: null, monthsEarlier: null }))).toBe(
      "Цель «Ноутбук» без взносов не закроется.",
    );
    expect(goalLine(preset(null))).toBeNull();
  });
  it("sends null when a category switch lands on its default", () => {
    expect(essentialSwitch({ essential: false, essentialDefault: false })).toBe(true);
    expect(essentialSwitch({ essential: true, essentialDefault: false })).toBeNull();
    expect(essentialSwitch({ essential: true, essentialDefault: true })).toBe(false);
    expect(essentialSwitch({ essential: false, essentialDefault: true })).toBeNull();
  });
});
