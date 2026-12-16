import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ReserveCard } from "./ReserveCard";

const card = (days: number | null) =>
  render(
    <ReserveCard
      reserve={{
        days,
        savings: 630_000,
        essentialMonth: 300_000,
        targetDays: 90,
        missingToTarget: 270_000,
      }}
      free={25_290}
      days={`${days} дня`}
      missing="Накопительных счетов нет"
    />,
  );
const marker = (c: HTMLElement) => c.querySelector<HTMLElement>(".nv-ruler-bar b")!.style.left;

describe("reserve card", () => {
  it("shows the days, the months and what is missing to the target", () => {
    card(63);
    expect(screen.getByText("63 дня")).toBeInTheDocument();
    expect(screen.getByText("≈ 2 мес без дохода")).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAccessibleName(/63 дня/);
    expect(screen.getByText(/До 3 месяцев не хватает 270 000 ₸/)).toBeInTheDocument();
  });
  it("says first that it is not the day the money runs out", () => {
    card(63);
    fireEvent.click(screen.getByRole("button", { name: "Как это работает" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Это не «когда закончатся все деньги»");
    expect(dialog).toHaveTextContent("630 000 ₸ ÷ 300 000 ₸ × 30 = 63");
    expect(dialog).toHaveTextContent("Не входят");
  });
  it("keeps the marker inside the ruler", () => {
    const zero = card(0);
    expect(marker(zero.container)).toBe("0%");
    zero.unmount();
    expect(marker(card(400).container)).toBe("100%");
  });
  it("explains what is missing instead of a number", () => {
    card(null);
    expect(screen.getByText("Накопительных счетов нет")).toBeInTheDocument();
    expect(screen.queryByRole("img")).toBeNull();
  });
});
