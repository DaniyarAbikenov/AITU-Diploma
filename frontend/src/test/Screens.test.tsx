import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { liveStops } from "@/entities/plan";
import type { LiveProps } from "@/shared/model/types";
import type { MoneyPlan } from "@/shared/api/types";
import { accounts, db } from "@/shared/api/mock";
import { signIn, signOut } from "@/shared/lib/auth";
vi.mock("@/shared/ui/charts", () => ({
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
async function show(tab: string, mode: "demo" | "live" = "demo") {
  if (mode === "live") await signIn("mock@example.com");
  window.history.pushState({}, "", `/navigator?mode=${mode}&tab=${tab}`);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  if (mode === "live")
    await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
  else await screen.findByTestId("nav-mode-label");
}
const text = (el: Element) => (el.textContent ?? "").replace(/\s+/g, " ").trim();
const all = (selector: string) => [...document.querySelectorAll(selector)].map(text);

beforeEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("scrollTo", () => {});
  signOut();
  accounts.forEach((a) =>
    Object.assign(a, { kind: "current", confirmed: true, balanceKnown: true }),
  );
});

describe("demo: Plan", () => {
  it("shows the December figures taken from the schedule and says what is not set", async () => {
    await show("month");
    await screen.findByText("Статьи месяца");
    expect(all(".nv-figures > div")).toEqual([
      "На счёте 27 ноября485 000 ₸расчётный остаток демо",
      "Доход по расписанию+550 000 ₸выплаты декабря",
      "Платежи по расписанию−177 900 ₸обязательные платежи декабря",
      "Остаток в конце месяца857 100 ₸счёт плюс доход минус платежи",
    ]);
    const rows = all(".nv-table tbody tr");
    expect(rows[0]).toContain("177 900 ₸");
    expect(rows[1]).toContain("250 000 ₸");
    expect(rows.slice(2).every((r) => r.includes("не задано"))).toBe(true);
    expect(screen.getByText("Разрыва по датам нет")).toBeInTheDocument();
    expect(screen.getByText(/Самый низкий остаток до зарплаты — 307 100 ₸/)).toBeInTheDocument();
    expect(screen.queryByText(/navigator-demo-v1/)).toBeNull();
  });
  it("lists the remainder after each event and marks the nearest payment", async () => {
    await show("dates");
    fireEvent.click(await screen.findByRole("button", { name: "Лента" }));
    await screen.findByText("Самый низкий остаток до зарплаты");
    expect(all(".nv-dates li")).toEqual([
      "5декАренда5 декабря. ближайший платёж · останется 340 000 ₸−145 000 ₸",
      "10декКоммунальные услуги10 декабря. останется 307 100 ₸−32 900 ₸",
      "25декЗарплата25 декабря. останется 857 100 ₸+550 000 ₸",
    ]);
    expect(document.querySelectorAll(".nv-dates li.next")).toHaveLength(1);
  });
});

describe("demo: Operations", () => {
  it("prints the large date once per day and filters by search", async () => {
    await show("transactions");
    fireEvent.click(await screen.findByRole("button", { name: /Открыть историю/ }));
    await screen.findByRole("dialog", { name: "История операций" });
    expect(all(".nv-ops .nv-date")).toEqual(["27ноя", "26ноя", "", "25ноя", "", "", "24ноя"]);
    fireEvent.change(screen.getByLabelText("Найти операцию"), { target: { value: "аренда" } });
    expect(all(".nv-ops .nv-date")).toEqual(["25ноя"]);
  });
  it("keeps one block of tools with the history button, the category chart stands on the page", async () => {
    await show("transactions");
    const heading = await screen.findByRole("heading", { name: "Инструменты" });
    const head = heading.closest(".nv-block-head")!;
    expect(head.querySelector("button")).toHaveAccessibleName("Открыть историю");
    expect(await screen.findByRole("heading", { name: "Расходы по категориям" })).toBeVisible();
    expect(document.querySelectorAll(".nv-ops-main")).toHaveLength(1);
    expect(document.querySelector(".nv-aside")).toBeNull();
  });
});

describe("working mode uses the same screens", () => {
  const stops = (
    committed: number,
    dated: { payments: { date: string; amount: number; name: string }[] },
  ) =>
    liveStops(
      { today: "2026-10-19", snap: { confirmedIncomes: [] } } as unknown as LiveProps,
      { asOf: "2026-10-19", liquid: 500000, protected: 0 } as unknown as MoneyPlan,
      {
        days: 10,
        until: "2026-10-28",
        horizon: "fixed",
        mode: "normal",
        needsDaily: 0,
        needsSource: "stated",
        deficitDate: null,
        runwayDays: null,
        paymentsCover: 0,
        paymentOrder: [],
        tags: [],
        message: null,
        committed,
        needs: 0,
        safeDaily: 1000,
        limitDaily: 1000,
        freeDaily: 1000,
        incoming: [],
        tightDay: 0,
        tightLeft: 0,
        tightPayments: 0,
        tightNeeds: 0,
        tightIncome: 0,
        deficit: 0,
        payments: dated.payments,
      },
    );
  const dated = { payments: [{ date: "2026-10-21", amount: 30000, name: "Аренда" }] };
  it("draws the server's dated payments of the horizon", () => {
    expect(stops(30000, dated).map((x) => x.kind)).toEqual(["today", "next", "salary"]);
  });
  it("calls the server date today only when it is the current date", () => {
    expect(stops(30000, dated)[0].when).toBe("Сегодня, 19 октября");
    const stale = liveStops(
      { today: "2026-11-30", snap: { confirmedIncomes: [] } } as unknown as LiveProps,
      { asOf: "2026-10-19", liquid: 1, protected: 0 } as unknown as MoneyPlan,
      {
        days: 1,
        until: "2026-10-19",
        horizon: "fixed",
        mode: "normal",
        needsDaily: 0,
        needsSource: "stated",
        deficitDate: null,
        runwayDays: null,
        paymentsCover: 0,
        paymentOrder: [],
        tags: [],
        message: null,
        committed: 0,
        needs: 0,
        safeDaily: 1,
        limitDaily: 1,
        freeDaily: 1,
        incoming: [],
        tightDay: 0,
        tightLeft: 0,
        tightPayments: 0,
        tightNeeds: 0,
        tightIncome: 0,
        deficit: 0,
      },
    );
    expect(stale[0].when).toBe("На 19 октября");
  });
  it("draws only the server total when the server gives no dated list", () => {
    const committed = 30000;
    const result = stops(committed, { payments: [] });
    expect(result.some((x) => x.kind === "next")).toBe(false);
    expect(result[1].what).toBe("Подтверждённые платежи за срок. Даты смотрите в «Плане».");
    expect(result[1].amount).toContain(committed.toLocaleString("ru-RU").replace(/\s/g, " "));
  });
  it("lists confirmed events by date without inventing a remainder", async () => {
    db.obligations[0].confirmed = true;
    await show("dates", "live");
    await screen.findByText(/без повседневных трат/i);
    expect(all(".nv-dates li").length).toBeGreaterThan(0);
    expect(all(".nv-dates li").join(" ")).not.toContain("останется");
  });
  it("shows a month with unknown values as not entered, not as zero", async () => {
    await show("month", "live");
    const table = await screen.findByRole("table");
    expect(within(table).getByText("Доходы")).toBeInTheDocument();
    expect(within(table).getByText("Все расходы")).toBeInTheDocument();
    expect(all(".nv-figures dt")).toHaveLength(4); // the PDF design shows the day limit as the fourth figure of the month
  });
});
