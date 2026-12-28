import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DebtLoad } from "./DebtLoad";

vi.mock("@/shared/ui/charts", () => ({ Chart: () => <div>график</div> }));

const point = (month: string, dti: number) => ({
  month,
  dti,
  level: "ok",
  status: "ok",
  income: 500000,
  debt: 100000,
  payments: 1,
  extra: 0,
  expectedIncome: 500000,
  okBelow: 0.3,
  riskFrom: 0.5,
});

describe("DebtLoad: a month of the series opens its details", () => {
  it("shows the figure, the income, the debt and the payments of the picked month", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    qc.setQueryData(["dti"], [point("2026-10", 0.2), point("2026-11", 0.25)]);
    qc.setQueryData(
      ["dti", "payments", "2026-10"],
      [{ id: "1", date: "2026-10-05", merchant: "Kaspi Кредит", amount: 100000 }],
    );
    render(
      <QueryClientProvider client={qc}>
        <DebtLoad notify={() => {}} />
      </QueryClientProvider>,
    );
    const months = screen.getByRole("group", { name: "Подробности по месяцам" });
    fireEvent.click(months.querySelectorAll("button")[0]);
    expect(await screen.findByRole("dialog")).toHaveTextContent("Kaspi Кредит");
    expect(screen.getByRole("dialog")).toHaveTextContent("Доход за месяц");
    expect(screen.getByRole("dialog")).toHaveTextContent("Платежи по долгам");
  });
});
