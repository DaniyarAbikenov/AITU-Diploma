import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { DailyCalculator, dailyAmount } from "./DailyCalculator";
import { ru } from "@/shared/i18n/ru";

afterEach(cleanup);
const t = ru.dailyCalculator;
const type = (label: RegExp | string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

it("sets the payments aside and divides the rest by the days", () => {
  expect(dailyAmount(41_000, 18_800, 9)).toEqual({ safeDaily: 2466, deficit: 0 });
  expect(dailyAmount(10_000, 15_000, 5)).toEqual({ safeDaily: 0, deficit: 5000 });
  expect(dailyAmount(5000, 0, 1)).toEqual({ safeDaily: 5000, deficit: 0 });
});

it("answers the question of the headline before anything is typed", () => {
  render(<DailyCalculator id="c" />);
  expect(ru.landingV3.h1a.replace(/\s/g, " ")).toContain("41 000");
  expect(screen.getByRole("status").textContent).toContain("2 466 ₸");
  expect(screen.getByText(new RegExp(t.example.slice(0, 10)))).toBeTruthy();
});

it("recalculates while typing, and says what is missing", () => {
  render(<DailyCalculator id="c" />);
  type(t.card, "100000");
  type(t.days, "10");
  expect(screen.getByRole("status").textContent).toContain("8 120 ₸");
  type(new RegExp(`^${t.payments}`), "130000");
  expect(screen.getByRole("status").textContent).toContain(t.short);
  expect(screen.getByRole("status").textContent).toContain("30 000 ₸");
  type(t.days, "");
  expect(screen.getByRole("status").textContent).toContain("—");
  type(t.days, "99999999");
  expect(screen.getByRole("status").textContent).toContain("—");
});
