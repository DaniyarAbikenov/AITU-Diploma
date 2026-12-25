import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import type { IncomeSource } from "@/shared/api/types";
import { ConfirmIncomeHint } from "./ConfirmIncomeHint";

const income = (id: string, confirmed: boolean, rejected = false): IncomeSource => ({
  id,
  name: "Зарплата",
  amount: 620_000,
  dayOfMonth: 5,
  confirmed,
  rejected,
});
const show = (incomes: IncomeSource[]) =>
  render(<ConfirmIncomeHint incomes={incomes} asOf="2026-12-01" notify={() => {}} />);

describe("the hint to confirm income above the forecast", () => {
  it("offers to confirm income found in the statements", () => {
    show([income("1", false)]);
    expect(screen.getByRole("button", { name: "Подтвердить доход" })).toBeTruthy();
  });
  it("says nothing when every income is confirmed or rejected", () => {
    show([income("1", true), income("2", false, true)]);
    expect(screen.queryByRole("button", { name: "Подтвердить доход" })).toBeNull();
  });
});
