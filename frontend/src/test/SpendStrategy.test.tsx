import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { MoneyPlan, SpendStrategies } from "@/shared/api/types";
import { api } from "@/shared/api/client";
import { SpendStrategy } from "@/features/strategy";

const goal = {
  id: "1",
  name: "Ноутбук",
  baseEta: "2027-06",
  eta: "2027-06",
  monthsEarlier: 0,
  extraMonthly: 0,
};
const strategies = (over: Partial<SpendStrategies> = {}): SpendStrategies => ({
  chosen: null,
  days: 16,
  until: "2026-11-04",
  historyDays: 89,
  windowDays: 90,
  enoughDays: 60,
  lowData: false,
  needsPerDay: null,
  goalReserve: 32_000,
  items: [
    {
      id: "save",
      daily: 3_000,
      source: "history",
      capped: false,
      goal: { ...goal, eta: "2027-02", monthsEarlier: 4, extraMonthly: 120_000 },
    },
    {
      id: "normal",
      daily: 5_000,
      source: "history",
      capped: false,
      goal: { ...goal, eta: "2027-04", monthsEarlier: 2, extraMonthly: 60_000 },
    },
    { id: "max", daily: 7_000, source: "limit", capped: false, goal },
  ],
  ...over,
});
const show = (s: SpendStrategies | null) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <SpendStrategy data={{ strategies: s } as MoneyPlan} go={vi.fn()} notify={vi.fn()} />
    </QueryClientProvider>,
  );

describe("spending strategy switch (SoT-015)", () => {
  it("shows the server's figures for the picked pace and stores a new pick", async () => {
    const put = vi.spyOn(api, "setSpendStrategy");
    show(strategies());
    expect(screen.getByRole("button", { name: "Нормальный темп" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByText(/5\s000/)).toBeInTheDocument();
    expect(screen.getByText("по тратам за 90 дней")).toBeInTheDocument();
    expect(screen.queryByText(/Мало данных/)).not.toBeInTheDocument();
    expect(
      screen.getByText("Цель «Ноутбук»: апрель 2027 — на 2 месяца раньше плана."),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Свободно" }));
    await waitFor(() => expect(put).toHaveBeenCalledWith("max"));
  });
  it("marks a short history and tells why the habit is cut", () => {
    const s = strategies({ chosen: "normal", lowData: true, historyDays: 20 });
    s.items[1] = { ...s.items[1], daily: 7_000, capped: true };
    show(s);
    expect(screen.getByText("Мало данных: 20 из 60 дн.")).toBeInTheDocument();
    expect(screen.getByText(/Траты известны за 20 дн\. из последних 90/)).toBeInTheDocument();
    expect(screen.getByText(/Ваш обычный темп выше/)).toBeInTheDocument();
  });
  it("shows the window and the threshold the admin set", () => {
    show(
      strategies({
        chosen: "save",
        lowData: true,
        historyDays: 25,
        windowDays: 30,
        enoughDays: 28,
      }),
    );
    expect(screen.getByText("по тратам за 30 дней")).toBeInTheDocument();
    expect(screen.getByText("Мало данных: 25 из 28 дн.")).toBeInTheDocument();
  });
  it("asks for history or needs when there is nothing to go by, and hides without a limit", () => {
    const s = strategies();
    s.items[1] = { ...s.items[1], daily: null, source: "none", goal: null };
    show(s);
    expect(screen.getByText(/Чтобы посчитать темп, загрузите выписку/)).toBeInTheDocument();
    const { container } = show(null);
    expect(container).toBeEmptyDOMElement();
  });
});
