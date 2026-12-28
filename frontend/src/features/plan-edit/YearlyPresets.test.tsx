import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { YearlyPresets } from "./YearlyPresets";
import type { PlannedPayment } from "@/shared/api/types";

const shown = (planned: PlannedPayment[]) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <YearlyPresets planned={planned} notify={vi.fn()} />
    </QueryClientProvider>,
  );

describe("YearlyPresets: suggestions, not a fixed list", () => {
  it("a chip fills the name, the name stays free text", () => {
    shown([]);
    fireEvent.click(screen.getByRole("button", { name: "Страховка" }));
    const name = screen.getByLabelText("Название") as HTMLInputElement;
    expect(name.value).toBe("Страховка");
    fireEvent.change(name, { target: { value: "Кружок у дочери" } });
    expect(name.value).toBe("Кружок у дочери");
    expect(screen.getByRole("button", { name: "Страховка" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
  });
  it("asks for the missing amount and date instead of guessing", () => {
    shown([]);
    fireEvent.change(screen.getByLabelText("Название"), { target: { value: "Кружок" } });
    fireEvent.click(screen.getByRole("button", { name: "Добавить" }));
    expect(screen.getByText("Укажите название, сумму и дату")).toBeInTheDocument();
  });
});
