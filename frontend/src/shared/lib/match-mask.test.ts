import { describe, expect, it } from "vitest";
import { maskTooShort, matchesMask } from "./match-mask";

const text = "Услуги Қазақтелеком по лицевому счету 000000";
describe("masks", () => {
  it.each([
    ["ҚАЗАҚТЕЛЕКОМ", true],
    ["услуги*счету", true],
    ["  Услуги   Қазақтелеком ", true],
    ["счету*услуги", false],
    ["Beeline", false],
    ["", true],
  ])("%s → %s", (mask, hit) => expect(matchesMask(mask, text)).toBe(hit));
  it("does not overlap the parts and needs three letters or digits", () => {
    expect(matchesMask("abc*bcd", "abcd")).toBe(false);
    expect([maskTooShort("**"), maskTooShort("a*b"), maskTooShort("қаз")]).toEqual([
      true,
      true,
      false,
    ]);
  });
});
