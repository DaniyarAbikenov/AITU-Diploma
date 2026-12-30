import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { liveDayEvents } from "@/entities/day";
import { accounts, db } from "@/shared/api/mock";
import { formatDate } from "@/shared/lib/format";
import { signIn, signOut } from "@/shared/lib/auth";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: ({ onDay }: { onDay?: (d: string) => void }) => (
    <button onClick={() => onDay?.("2026-10-21")}>День графика</button>
  ),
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
async function show(tab: string) {
  await signIn("mock@example.com");
  window.history.pushState({}, "", `/navigator?tab=${tab}`);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
}
const text = (el: Element) => (el.textContent ?? "").replace(/\s+/g, " ").trim();
const rows = (dialog: HTMLElement) => [...dialog.querySelectorAll(".nv-op-name strong")].map(text);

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

describe("a date opens the operations of its day", () => {
  it("goes to the neighbouring day, says when a day is empty, and closes", async () => {
    await show("forecast");
    fireEvent.click(await screen.findByText("День графика"));
    await screen.findByRole("dialog", { name: "21 октября 2026" });
    fireEvent.click(screen.getByRole("button", { name: "Предыдущий день" }));
    await screen.findByRole("dialog", { name: "20 октября 2026" });
    fireEvent.click(screen.getByRole("button", { name: "Следующий день" }));
    const empty = await screen.findByRole("dialog", { name: "21 октября 2026" });
    await waitFor(() => expect(empty).toHaveTextContent("Операций за этот день нет."));
    expect(empty).not.toHaveTextContent("Поступило");
    fireEvent.keyDown(empty, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
  it("asks the server for that one day, all accounts", async () => {
    await show("transactions");
    // the operations to check (with their days) are in the «Категории» window; the month is chosen above the page
    fireEvent.click(await screen.findByRole("button", { name: "Предыдущий месяц" }));
    fireEvent.click(await screen.findByRole("button", { name: /^Категории/ }));
    fireEvent.click(await screen.findByRole("button", { name: /в других месяцах/ }));
    fireEvent.click(await screen.findByRole("button", { name: "По дате" }));
    const button = (
      await screen.findAllByRole("button", { name: /\d{4}: операции за день/ })
    )[0] as HTMLElement;
    fireEvent.click(button);
    const dialog = await screen.findByRole("dialog", { name: /^\d{1,2} \S+ \d{4}$/ });
    await waitFor(() => expect(rows(dialog).length).toBeGreaterThan(0));
    const date = db.transactions.find((t) =>
      button.getAttribute("aria-label")!.startsWith(formatDate(t.date, true)),
    )!.date;
    expect(rows(dialog).sort()).toEqual(
      db.transactions
        .filter((t) => t.date === date)
        .map((t) => t.merchant.replace(/\s+/g, " ").trim())
        .sort(),
    );
  });
  it("a click on the forecast chart opens the day", async () => {
    await show("forecast");
    fireEvent.click(await screen.findByText("День графика"));
    expect(await screen.findByRole("dialog", { name: "21 октября 2026" })).toBeInTheDocument();
  });
});

describe("schedule of a working-mode day", () => {
  const data = (extra: object) =>
    ({
      today: "2026-12-01",
      obligations: [],
      incomes: [],
      planned: [],
      snap: { unlocks: [] },
      ...extra,
    }) as unknown as Parameters<typeof liveDayEvents>[1];
  const rent = { id: "1", name: "Аренда", amount: 100, dayOfMonth: 31, confirmed: true };
  it("moves the 31st to the last day of a shorter month", () => {
    expect(liveDayEvents("2027-02-28", data({ obligations: [rent] }))).toHaveLength(1);
    expect(liveDayEvents("2027-02-27", data({ obligations: [rent] }))).toHaveLength(0);
  });
  it("does not project regular events into past months, and leaves out rejected and finished ones", () => {
    expect(liveDayEvents("2026-10-31", data({ obligations: [rent] }))).toEqual([]);
    const gone = [
      { ...rent, rejected: true },
      { ...rent, endsAt: "2026-11" },
    ];
    expect(liveDayEvents("2026-12-31", data({ obligations: gone }))).toEqual([]);
  });
  it("says which payments are paid and which wait for confirmation", () => {
    const list = [
      { ...rent, markedPaid: ["2026-12"] },
      { ...rent, id: "2", name: "Интернет", confirmed: false },
    ];
    expect(liveDayEvents("2026-12-31", data({ obligations: list })).map((e) => e.note)).toEqual([
      "обязательный платёж · оплачен",
      "обязательный платёж · ждёт подтверждения",
    ]);
  });
  it("shows no figure when a rule has none for the month", () => {
    const ruled = { ...rent, rule: { amountsByMonth: {} } };
    expect(liveDayEvents("2026-12-31", data({ obligations: [ruled] }))[0].amount).toBe("—");
  });
});
