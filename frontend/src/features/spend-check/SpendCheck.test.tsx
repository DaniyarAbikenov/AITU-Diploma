import { describe, expect, it } from "vitest";
import type { SpendCheck } from "@/shared/api/types";
import { verdictLines } from "./words";

const base: SpendCheck = {
  asOf: "2026-10-20",
  amount: 12_000,
  verdict: "yes",
  mode: "normal",
  modeAfter: "normal",
  limitBefore: 20_000,
  limitAfter: 19_000,
  deficitBefore: 0,
  deficitAfter: 0,
  deficitDate: null,
  until: "2026-10-31",
  days: 12,
  maxToday: 240_000,
};
const text = (c: SpendCheck) =>
  verdictLines(c)
    .join(" ")
    .replace(/\u00a0/g, " ");

describe("spend check words", () => {
  it("says how the limit moves, until when the money lasts and the most to spend", () => {
    expect(text(base)).toContain("Сумма на день была 20 000 ₸, станет 19 000 ₸.");
    expect(text(base)).toContain("Денег хватает до 31 октября.");
    expect(text(base)).toContain("Сегодня можно потратить до 240 000 ₸.");
  });
  it("names the day and the sum when the purchase makes a shortage", () => {
    const c = {
      ...base,
      verdict: "no" as const,
      deficitAfter: 20_000,
      deficitDate: "2026-10-20",
      maxToday: 30_000,
    };
    expect(text(c)).toContain("Деньги закончатся 20 октября, не хватит 20 000 ₸.");
    expect(text(c)).toContain("Сегодня можно потратить до 30 000 ₸.");
  });
  it("says it when the money was short already, and offers nothing to spend", () => {
    const c = {
      ...base,
      verdict: "no" as const,
      deficitBefore: 30_000,
      deficitAfter: 30_100,
      maxToday: 0,
    };
    expect(text(c)).toBe("Денег и так не хватает 30 000 ₸, с этой тратой не хватит 30 100 ₸.");
  });
});
