import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "./Navigator";
import { accounts, db } from "@/api/mock";
import { signIn, signOut } from "@/lib/auth";
vi.mock("@/components/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

function storage() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    clear: () => values.clear(),
  };
}
async function open() {
  await signIn("mock@example.com");
  window.history.replaceState(null, "", "/navigator?mode=live&tab=reserve");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { name: "Подушка в месяцах" });
}

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("confirm", () => true);
  vi.stubGlobal("scrollTo", () => {});
  signOut();
  db.assets = [];
  db.me.essentialExpenses = null;
  accounts.forEach((a) =>
    Object.assign(a, { kind: "current", confirmed: true, balanceKnown: true }),
  );
});

describe("Запас прочности", () => {
  it("does not make up a cushion while the expenses are unknown", async () => {
    await open();
    expect(await screen.findByText(/Не заданы обязательные расходы/)).toBeInTheDocument();
    expect(screen.queryByText(/Цель: /)).toBeNull();
  });

  it("shows the cushion as a link to where the number comes from, and what is above the target", async () => {
    db.me.essentialExpenses = 100_000;
    await open();
    const cushion = screen.getByRole("heading", { name: "Подушка в месяцах" }).closest("section")!;
    const link = await within(cushion).findByRole("link", { name: /Откуда это число/ });
    expect(link.getAttribute("href")).toContain("n=cushion_months");
    expect(link).toHaveTextContent("7 мес.");
    expect(within(cushion).getByText(/Цель: 6 мес\./)).toBeInTheDocument();
    expect(within(cushion).getByText(/Выше цели на 1 мес\./)).toBeInTheDocument();
  });

  it("runs a stress scenario with one click and shows before and after", async () => {
    db.me.essentialExpenses = 100_000;
    await open();
    const stress = screen.getByRole("heading", { name: "Что если…" }).closest("section")!;
    fireEvent.click(await within(stress).findByRole("button", { name: "Потеря работы" }));
    const table = await within(stress).findByRole("table");
    expect(within(table).getByRole("row", { name: /Запас без дохода/ })).toBeInTheDocument();
    expect(
      within(table).getByRole("row", { name: /Вероятность кассового разрыва/ }),
    ).toHaveTextContent("60");
    expect(within(table).getByRole("row", { name: /Лимит в день/ })).toBeInTheDocument();
    fireEvent.click(within(stress).getByRole("button", { name: "Потеря работы" })); // the same button closes it
    await waitFor(() => expect(within(stress).queryByRole("table")).toBeNull());
  });

  it("shows what is left after a sale, and the sale terms, for property from the profile", async () => {
    db.me.essentialExpenses = 100_000;
    db.assets = [
      {
        id: "as-1",
        kind: "property",
        name: "Квартира",
        value: 20_000_000,
        valuedOn: "2026-06-01",
        producesIncome: false,
        encumbered: true,
        debt: 5_000_000,
        equity: 15_000_000,
      },
    ];
    await open();
    const panel = screen
      .getByRole("heading", { name: "Ликвидность имущества" })
      .closest("section")!;
    const row = await within(panel).findByRole("article", { name: "Квартира" });
    expect(within(row).getByText(/В руки после продажи/)).toBeInTheDocument();
    expect(within(row).getByText(/обременение 5/)).toBeInTheDocument();
    expect(within(row).getByText("Варианты")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Имущество" })).toBeInTheDocument(); // the property panel itself
  });
});
