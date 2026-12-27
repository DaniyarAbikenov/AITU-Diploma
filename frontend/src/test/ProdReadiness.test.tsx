import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { api } from "@/shared/api/client";
import { accounts, db } from "@/shared/api/mock";
import { getSession, signIn, signOut } from "@/shared/lib/auth";
import { parseTarget } from "@/shared/routing/url-state";
import { choose, optionTexts } from "@/test/choose";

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
async function open(url = "/navigator") {
  window.history.replaceState(null, "", url);
  await signIn("mock@example.com");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
}
const leg = (id: string, accountId: string, amount: number, group: string) => ({
  id,
  date: "2026-11-20",
  amount,
  currency: "KZT",
  merchant: `Перевод ${id}`,
  categoryId: "transfers",
  accountId,
  needsReview: false,
  internal: true,
  kind: "transfer_own" as const,
  kindSource: "auto" as const,
  source: "import" as const,
  transferGroup: group,
  counterAccountId: accountId === "acc-kaspi" ? "acc-halyk" : "acc-kaspi",
});

beforeEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("confirm", () => true);
  signOut();
  accounts.forEach((a) =>
    Object.assign(a, { kind: "current", confirmed: true, balanceKnown: true }),
  );
  accounts[1].kind = "deposit";
});
afterEach(() => {
  vi.unstubAllEnvs();
  window.history.replaceState(null, "", "/");
});

describe("profile", () => {
  it("lets the person rename an account", async () => {
    await open("/navigator?tab=profile&section=finance");
    const row = (await screen.findAllByRole("button", { name: /^Изменить$/ }))[0];
    fireEvent.click(row);
    const form = await screen.findByRole("form", { name: /^Изменить:/ });
    fireEvent.change(within(form).getByLabelText("Название счёта"), {
      target: { value: "Зарплатная" },
    });
    fireEvent.click(within(form).getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(accounts[0].name).toBe("Зарплатная"));
  });
  it("keeps security in a block of its own and no setup or payments link", async () => {
    await open("/navigator?tab=profile&section=security");
    const block = (await screen.findByRole("heading", { name: /Безопасность/ })).closest(
      "section",
    )!;
    expect(block.id).toBe("security");
    expect(within(block).getByRole("button", { name: /Сменить пароль/ })).toBeInTheDocument();
    // design v2: deleting the account lives in the tab «Данные и приватность»
    expect(within(block).queryByRole("button", { name: /Удалить аккаунт/ })).toBeNull();
    expect(screen.queryByText("Начальная настройка")).toBeNull();
    expect(screen.queryByRole("link", { name: "Открыть настройку" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Платежи и доходы" })).toBeNull();
  });
  it("keeps the deletion of the account in the data tab", async () => {
    await open("/navigator?tab=profile&section=data");
    await screen.findByRole("tab", { name: /Данные и приватность/ });
    const block = (await waitFor(() => document.getElementById("data")))!;
    expect(block.id).toBe("data");
    expect(within(block).getByRole("button", { name: /Удалить аккаунт/ })).toBeInTheDocument();
  });
  it("shows a sign-out button on every screen and ends the session", async () => {
    await open();
    expect(getSession()).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Меню аккаунта" }));
    fireEvent.click(screen.getByRole("button", { name: "Выйти" }));
    await waitFor(() => expect(getSession()).toBeNull());
  });
});

describe("operations", () => {
  beforeEach(() => {
    db.transactions.unshift(
      leg("pa", "acc-kaspi", -50_000, "g1"),
      leg("pb", "acc-halyk", 50_000, "g1"),
    );
  });
  afterEach(() => {
    db.transactions = db.transactions.filter((t) => !["pa", "pb"].includes(t.id));
  });
  it("opens with the filter from the address already chosen", async () => {
    await open("/navigator?tab=transactions&kind=transfers&month=all");
    expect(await screen.findByText("Перевод pa")).toBeInTheDocument();
    expect(screen.getByLabelText("Тип")).toHaveAttribute("value", "transfers");
    expect(screen.getByLabelText("Месяц")).toHaveAttribute("value", "all");
    // an ordinary purchase is not a transfer
    expect(document.querySelector(".nv-ops")?.textContent).not.toContain("Glovo");
    // choosing another filter is written back to the address
    choose(screen.getByLabelText("Тип"), "");
    expect(window.location.search).not.toContain("kind=");
  });
  it("shows only operations with an unconfirmed category when asked by the address", async () => {
    db.transactions.unshift({
      ...leg("pc", "acc-kaspi", -700, "x"),
      transferGroup: null,
      kind: "expense",
      internal: false,
      needsReview: true,
      merchant: "Неясный магазин",
    });
    try {
      await open("/navigator?tab=transactions&review=1&month=all");
      expect(await screen.findByText("Неясный магазин")).toBeInTheDocument();
      expect(screen.queryByText("Перевод pa")).toBeNull();
      fireEvent.click(screen.getByRole("button", { name: "Показать все операции" }));
      expect(await screen.findByText("Перевод pa")).toBeInTheDocument();
    } finally {
      db.transactions = db.transactions.filter((t) => t.id !== "pc");
    }
  });
  it("offers to apply a category to the whole merchant as a 5 s toast", async () => {
    db.transactions.unshift({
      ...leg("pd", "acc-kaspi", -700, "x"),
      transferGroup: null,
      kind: "expense",
      internal: false,
      needsReview: true,
      merchant: "Неясный магазин 2",
    });
    try {
      await open("/navigator?tab=transactions&month=all");
      fireEvent.click(await screen.findByRole("button", { name: /^Категории/ }));
      fireEvent.click(await screen.findByRole("button", { name: "По дате" }));
      const select = await screen.findByLabelText(
        /Категория: Неясный магазин 2/,
        {},
        { timeout: 4000 },
      );
      expect(
        screen.queryByRole("button", {
          name: /Применить категорию .* ко всем операциям «Неясный магазин 2»/,
        }),
      ).toBeNull();
      vi.useFakeTimers({ shouldAdvanceTime: true });
      choose(select, "food");
      const apply = await screen.findByRole("button", {
        name: /Применить категорию .* ко всем операциям «Неясный магазин 2»/,
      });
      const toast = apply.closest(".nv-toast-stack") as HTMLElement;
      expect(toast).not.toBeNull();
      // hovering holds it
      fireEvent.mouseEnter(toast);
      vi.advanceTimersByTime(6000);
      expect(apply).toBeInTheDocument();
      fireEvent.mouseLeave(toast);
      vi.advanceTimersByTime(5100);
      await waitFor(() =>
        expect(
          screen.queryByRole("button", {
            name: /Применить категорию .* ко всем операциям «Неясный магазин 2»/,
          }),
        ).toBeNull(),
      );
    } finally {
      vi.useRealTimers();
      db.transactions = db.transactions.filter((t) => t.id !== "pd");
    }
  });
  it("compares categories for the latest month when all months are chosen", async () => {
    const calls: string[] = [];
    const real = api.summary.bind(api);
    vi.spyOn(api, "summary").mockImplementation((month: string) => {
      calls.push(month);
      return real(month);
    });
    await open("/navigator?tab=transactions&month=all");
    // design v2: the chart lives in the window «Анализ»
    fireEvent.click(await screen.findByRole("button", { name: /Анализ/ }));
    const heading = await screen.findByRole("heading", {
      name: /Траты по категориям/,
      hidden: true,
    });
    expect(heading.textContent).not.toMatch(/Invalid|undefined/);
    expect(calls.length).toBeGreaterThan(0);
    expect(calls.every((m) => /^\d{4}-(0[1-9]|1[0-2])$/.test(m))).toBe(true);
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("names an account by its type in the choices", async () => {
    await open("/navigator?tab=transactions");
    fireEvent.click(await screen.findByRole("button", { name: /Открыть историю/ }));
    const select = await screen.findByLabelText("Счёт");
    const options = optionTexts(select);
    expect(options.some((t) => t?.includes("обычный счёт"))).toBe(true);
    expect(options.some((t) => t?.includes("депозит"))).toBe(true);
  });
  it("goes from one leg of a transfer to the other", async () => {
    await open("/navigator?tab=transactions&kind=transfers&month=all");
    await screen.findByText("Перевод pa");
    const link = screen.getAllByRole("button", { name: /Парная операция/ })[0];
    fireEvent.click(link);
    const d = await screen.findByRole("dialog");
    expect(d.textContent).toMatch(/Перевод p[ab]/);
    expect(window.location.search).toMatch(/op=p[ab]/);
    // from the card the first leg can be opened again
    fireEvent.click(within(d).getByRole("button", { name: "Открыть парную операцию" }));
    await waitFor(() => expect(window.location.search).toMatch(/op=p[ab]/));
  });
});

describe("hints", () => {
  it("a target of a card names the view and its filters", () => {
    expect(parseTarget("transactions?kind=transfers&month=all")).toEqual({
      tab: "transactions",
      extra: { kind: "transfers", month: "all" },
    });
    expect(parseTarget("goals")).toEqual({ tab: "goals", extra: {} });
  });
});

describe("production build", () => {
  it("has no demo mode, no switch and ignores ?mode=demo", async () => {
    vi.stubEnv("VITE_APP_ENV", "production");
    await open("/navigator?mode=demo");
    expect(screen.queryByRole("button", { name: "Демо" })).toBeNull();
    expect(screen.queryByTestId("nav-mode-label")).toBeNull();
    expect(screen.queryByText(/ДЕМО/)).toBeNull();
  });
  it("without a session asks to sign in and does not offer the demo", async () => {
    vi.stubEnv("VITE_APP_ENV", "production");
    window.history.replaceState(null, "", "/navigator?mode=demo");
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Navigator />
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Войдите, чтобы увидеть свои данные")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /демо/i })).toBeNull();
  });
});
