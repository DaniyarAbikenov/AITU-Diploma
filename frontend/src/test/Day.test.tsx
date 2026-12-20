import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { liveDayEvents } from "@/entities/day/live-day";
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
const day = (name: string) =>
  screen.findAllByRole("button", { name: `${name}: операции за день` }).then((x) => x[0]);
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
  it("operations list: every operation of the day, its totals, and closes", async () => {
    await show("transactions");
    fireEvent.click(await screen.findByRole("button", { name: /Открыть историю/ }));
    fireEvent.click(await day("25 ноября 2026"));
    const dialog = await screen.findByRole("dialog", { name: "25 ноября 2026" });
    expect(rows(dialog)).toEqual(["Зарплата", "Аренда квартиры", "Коммунальные услуги"]);
    expect(text(dialog.querySelector(".nv-day-totals")!)).toBe(
      "Поступило550 000 ₸Потрачено177 900 ₸",
    );
    expect(dialog).toHaveTextContent("среда");
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "25 ноября 2026" })).toBeNull(),
    );
  });
  it("goes to the neighbouring day and says when a day is empty", async () => {
    await show("transactions");
    fireEvent.click(await screen.findByRole("button", { name: /Открыть историю/ }));
    fireEvent.click(await day("27 ноября 2026"));
    fireEvent.click(await screen.findByRole("button", { name: "Предыдущий день" }));
    expect(rows(await screen.findByRole("dialog", { name: "26 ноября 2026" }))).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Следующий день" }));
    fireEvent.click(screen.getByRole("button", { name: "Следующий день" }));
    const empty = await screen.findByRole("dialog", { name: "28 ноября 2026" });
    expect(empty).toHaveTextContent("Операций за этот день нет.");
    expect(empty).not.toHaveTextContent("Поступило");
  });
  it("calendar: a future day shows its schedule separately from operations", async () => {
    await show("calendar");
    fireEvent.click(await day("5 декабря 2026"));
    const dialog = await screen.findByRole("dialog", { name: "5 декабря 2026" });
    expect(dialog).toHaveTextContent("Операций за этот день нет.");
    expect(within(dialog).getByText("По расписанию")).toBeInTheDocument();
    expect(rows(dialog)).toEqual(["Аренда"]);
  });
  it("an operation opens its editor above the day", async () => {
    await show("transactions");
    fireEvent.click(await screen.findByRole("button", { name: /Открыть историю/ }));
    fireEvent.click(await day("26 ноября 2026"));
    const dialog = await screen.findByRole("dialog", { name: "26 ноября 2026" });
    fireEvent.click(within(dialog).getByText("Magnum"));
    expect(await screen.findByText("Изменить операцию")).toBeInTheDocument();
  });
  it.each(["dates", "home"])("demo %s: a dated event opens its day", async (tab) => {
    await show(tab);
    fireEvent.click(await day("25 декабря 2026"));
    expect(rows(await screen.findByRole("dialog"))).toEqual(["Зарплата"]);
  });
  it("working mode: asks the server for that one day, all accounts", async () => {
    await show("transactions", "live");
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
  it("working mode: a click on the forecast chart opens the day", async () => {
    await show("forecast", "live");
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
