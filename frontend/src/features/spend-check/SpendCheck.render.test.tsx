import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/shared/api/client";
import type { SpendCheck as Check } from "@/shared/api/types";
import { SpendCheck } from "./SpendCheck";

const no: Check = {
  asOf: "2026-10-20",
  amount: 50_000,
  verdict: "no",
  mode: "normal",
  modeAfter: "needs",
  limitBefore: 2_500,
  limitAfter: 0,
  deficitBefore: 0,
  deficitAfter: 20_000,
  deficitDate: "2026-10-20",
  until: "2026-10-31",
  days: 12,
  maxToday: 30_000,
};
const view = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}
    >
      <SpendCheck />
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

describe("spend check field", () => {
  it("asks only when there is an amount, then shows the server's verdict", async () => {
    const ask = vi.spyOn(api, "spendCheck").mockResolvedValue(no);
    view();
    const button = screen.getByRole("button", { name: "Проверить" });
    expect(button).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Сумма, ₸"), { target: { value: "50 000" } });
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Лучше нет"));
    expect(ask).toHaveBeenCalledWith(50_000);
    expect(screen.getByRole("status")).toHaveTextContent("не хватит 20 000");
  });
  it("hides the old answer when the amount changes", async () => {
    vi.spyOn(api, "spendCheck").mockResolvedValue({
      ...no,
      verdict: "yes",
      deficitAfter: 0,
      deficitDate: null,
    });
    view();
    const input = screen.getByLabelText("Сумма, ₸");
    fireEvent.change(input, { target: { value: "5 000" } });
    fireEvent.click(screen.getByRole("button", { name: "Проверить" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Можно"));
    fireEvent.change(input, { target: { value: "6 000" } });
    expect(screen.queryByRole("status")).toBeNull();
  });
  it("says so when the check fails", async () => {
    vi.spyOn(api, "spendCheck").mockRejectedValue(new Error("x"));
    view();
    fireEvent.change(screen.getByLabelText("Сумма, ₸"), { target: { value: "100" } });
    fireEvent.click(screen.getByRole("button", { name: "Проверить" }));
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("Не удалось проверить"),
    );
  });
});
