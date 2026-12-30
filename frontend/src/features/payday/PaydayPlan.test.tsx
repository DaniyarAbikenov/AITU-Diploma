// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { PaydayPlan, PaydayRow } from "@/shared/api/types";
import { PaydayCard, SalarySplitPanel } from "./PaydayPlan";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const row = (r: Partial<PaydayRow> & Pick<PaydayRow, "key" | "type" | "name">): PaydayRow => ({
  id: null,
  mode: "fixed",
  value: 0,
  amount: 0,
  saved: null,
  total: null,
  due: null,
  payouts: null,
  ...r,
});
/** The figures of the approved mock-up. */
const plan = (over: Partial<PaydayPlan> = {}): PaydayPlan => ({
  status: "ready",
  applied: false,
  payout: { date: "2026-12-30", amount: 500_000, transactionIds: ["7"] },
  available: 540_000,
  coming: 0,
  mandatory: 177_900,
  needs: 120_000,
  cushion: 56_000,
  free: 186_100,
  canSave: 186_100,
  until: "2027-01-28",
  days: 30,
  stages: [{ days: 30, until: "2027-01-28", money: 362_100, needs: 120_000 }],
  heavy: [],
  variants: {},
  rows: [
    row({
      key: "reserve",
      type: "reserve",
      name: "Резерв",
      mode: "percent",
      value: 10,
      amount: 50_000,
    }),
    row({
      key: "goal:3",
      type: "goal",
      id: "3",
      name: "Отпуск",
      value: 40_000,
      amount: 40_000,
      saved: 160_000,
      total: 400_000,
    }),
    row({
      key: "planned:5",
      type: "planned",
      id: "5",
      name: "Страховка авто",
      value: 25_000,
      amount: 25_000,
      total: 75_000,
      due: "2027-03-20",
      payouts: 3,
    }),
  ],
  split: null,
  ...over,
});
const show = (node: React.ReactNode, data: PaydayPlan) => {
  const qc = new QueryClient({
    defaultOptions: { queries: { staleTime: Infinity, retry: false } },
  });
  qc.setQueryData(["paydayPlan"], data);
  render(<QueryClientProvider client={qc}>{node}</QueryClientProvider>);
};
const openWindow = async () => {
  fireEvent.click(screen.getByRole("button", { name: "Распределить" }));
  return within(await screen.findByRole("dialog"));
};
const type = (el: HTMLElement, value: string) => fireEvent.change(el, { target: { value } });

describe("«Распределить зарплату»", () => {
  it("counts what is left, adds an own item and sends the rows", async () => {
    const apply = vi.spyOn(api, "applyPaydayPlan").mockResolvedValue({ ok: true });
    show(<PaydayCard />, plan());
    expect(screen.getByText(/Пришла зарплата 500\s000\s₸/)).toBeInTheDocument();
    expect(screen.getByText(/до 28 января свободно 186\s100\s₸/)).toBeInTheDocument();
    const w = await openWindow();
    expect(w.getByRole("status")).toHaveTextContent(/Осталось распределить71\s100\s₸/);
    expect(w.getByText(/10 % зарплаты, 50\s000\s₸/)).toBeInTheDocument();
    fireEvent.click(w.getByRole("button", { name: "Добавить свой пункт" }));
    type(w.getByLabelText("Название"), "Родителям");
    type(w.getByLabelText("Сумма, ₸"), "30000");
    fireEvent.click(w.getByRole("button", { name: "Добавить" }));
    expect(w.getByText("сразу вычтется из лимита")).toBeInTheDocument();
    expect(w.getByRole("status")).toHaveTextContent(/41\s100\s₸/);
    fireEvent.click(w.getByRole("button", { name: "Применить" }));
    await waitFor(() => expect(apply).toHaveBeenCalled());
    expect(apply.mock.calls[0]![0]).toEqual({
      lines: [
        { type: "reserve", percent: 10 },
        { type: "goal", id: 3, amount: 40_000 },
        { type: "planned", id: 5, amount: 25_000 },
        { type: "own", name: "Родителям", amount: 30_000 },
      ],
      suggested: 115_000,
      keep: true,
    });
  });

  it("does not let more than is free be split", async () => {
    show(<PaydayCard />, plan());
    const w = await openWindow();
    type(w.getByLabelText("Отпуск, сумма в тенге"), "200000");
    expect(w.getByRole("status")).toHaveTextContent(/Не хватает88\s900\s₸/);
    expect(w.getByRole("alert")).toHaveTextContent("Распределено больше, чем свободно");
    expect(w.getByRole("button", { name: "Применить" })).toBeDisabled();
  });

  it("switches a sum to a percent of the salary and back", async () => {
    show(<PaydayCard />, plan());
    const w = await openWindow();
    fireEvent.click(w.getByRole("button", { name: "Отпуск: указать процентом" }));
    expect(w.getByLabelText("Отпуск, процент зарплаты")).toHaveValue("8");
    fireEvent.click(w.getByRole("button", { name: "Отпуск: указать суммой" }));
    expect(w.getByLabelText("Отпуск, сумма в тенге")).toHaveValue("40 000");
  });

  it("the month's plan lists the split salary and releases a held item", async () => {
    const done = vi.spyOn(api, "paydayItemDone").mockResolvedValue({ ok: true });
    const split: PaydayPlan["split"] = {
      date: "2026-12-30",
      until: "2027-01-28",
      keep: true,
      total: 70_000,
      items: [
        { key: "goal:3", type: "goal", name: "Отпуск", amount: 40_000, held: false, done: false },
        { key: "own:1", type: "own", name: "Родителям", amount: 30_000, held: true, done: false },
      ],
    };
    show(<SalarySplitPanel onNeeds={vi.fn()} />, plan({ applied: true, split }));
    expect(screen.getByRole("heading", { name: "Зарплата распределена" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Готово: Отпуск" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Готово: Родителям" }));
    await waitFor(() => expect(done.mock.calls[0]?.[0]).toBe("own:1"));
    expect(screen.getByRole("button", { name: "Изменить" })).toBeInTheDocument();
    expect(screen.queryByText(/Пришла зарплата/)).toBeNull();
  });
});
