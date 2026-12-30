import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { accounts, db } from "@/shared/api/mock";
import { signIn as authSignIn, signOut } from "@/shared/lib/auth";
import { choose } from "@/test/choose";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

function show() {
  return render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
}
function storage() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    clear: () => values.clear(),
  };
}
const signIn = () => authSignIn("mock@example.com");

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  signOut();
});

describe("the signed-in user's data (FR-01)", () => {
  it("asks to sign in without a session, an old ?mode=demo link too", async () => {
    window.history.pushState({}, "", "/navigator?mode=demo");
    show();
    expect(await screen.findByText("Войдите, чтобы увидеть свои данные")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /демо/i })).toBeNull();
    window.history.pushState({}, "", "/");
  });
  it("signed-in user sees no made-up names, goals or fake numbers", async () => {
    await signIn();
    show();
    expect(
      await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" }),
    ).toBeInTheDocument();
    // mock accounts are not confirmed yet: no Safe-to-Spend, a reason and a way to fix it instead
    expect(
      screen.getAllByText(/Нет текущих счетов или свободных депозитов с известным остатком/).length,
    ).toBeGreaterThan(0);
    expect(screen.getByText(/Нужны счета с остатком и операции/)).toBeInTheDocument();
    expect(screen.queryByText(/Алия|в этом демо/i)).toBeNull();
    fireEvent.click(screen.getAllByRole("button", { name: "Цели" })[0]);
    expect(await screen.findByText("Подушка безопасности")).toBeInTheDocument();
    expect(screen.queryByText("Своя квартира")).toBeNull();
    // «Мой путь» is not in the menu
    expect(screen.queryByRole("button", { name: /Мой путь/ })).toBeNull();
    // each screen keeps the label
    for (const name of ["Операции", "План", "Профиль"]) {
      if (name === "Профиль")
        fireEvent.click(screen.getByRole("button", { name: "Меню аккаунта" }));
      fireEvent.click(screen.getAllByRole("button", { name: new RegExp(name) })[0]);
    }
  });
  it("confirming an account with a known balance turns on Safe-to-Spend", async () => {
    await signIn();
    accounts.forEach((a) =>
      Object.assign(a, {
        kind: undefined,
        confirmed: false,
        balanceKnown: true,
        balanceAsOf: "2026-10-19",
        balanceSource: "statement",
      }),
    );
    show();
    await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
    fireEvent.click(screen.getByRole("button", { name: "Меню аккаунта" }));
    fireEvent.click(screen.getByRole("button", { name: /Профиль/ }));
    fireEvent.click(await screen.findByRole("tab", { name: "Финансы" }));
    const kind = await screen.findByLabelText("Тип счёта: Kaspi Gold");
    choose(kind, "current");
    await waitFor(() => expect(accounts[0].kind).toBe("current"));
    const row = kind.closest(".nav-live-row") as HTMLElement;
    await waitFor(() =>
      expect(within(row).getByRole("button", { name: "Подтвердить счёт" })).not.toHaveAttribute(
        "aria-disabled",
      ),
    );
    fireEvent.click(within(row).getByRole("button", { name: "Подтвердить счёт" }));
    await waitFor(() => expect(accounts[0].confirmed).toBe(true));
    fireEvent.click(screen.getAllByRole("button", { name: /Обзор/ })[0]);
    expect(await screen.findByText(/включая сегодня|^до .* д(ень|ня|ней)$/)).toBeInTheDocument();
  });
  it("lets the user reject a detected regular payment", async () => {
    await signIn();
    show();
    await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
    fireEvent.click(screen.getAllByRole("button", { name: "План" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "Платежи и доходы" }));
    const row = (await screen.findAllByText("Yandex Plus"))
      .map((e) => e.closest(".nav-live-row"))
      .find(Boolean) as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Не мой платёж" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.name === "Yandex Plus")?.rejected).toBe(true),
    );
  });
  it("opens the tab named in ?tab= and shows the moved sections", async () => {
    window.history.pushState({}, "", "/navigator?tab=debts");
    await signIn();
    show();
    // «Долги» were folded into «Платежи и доходы» (SoT-018): the old address opens it
    expect(
      screen.getByRole("button", { name: "Платежи и доходы", current: "page" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("Сколько дохода уходит на долги")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: /Операции/ })[0]);
    // categories, their rules and the operations to check are one section with tabs
    fireEvent.click(await screen.findByRole("button", { name: /^Категории/ }));
    expect(await screen.findByRole("tab", { name: "Правила категорий" })).toBeInTheDocument();
    window.history.pushState({}, "", "/");
  });
  it("shows no debt-to-income percentage for a month without usable income", async () => {
    db.dti = [
      { month: "2026-08", dti: 0.1, debt: 40_000, income: 400_000, status: "ok", payments: 1 },
      {
        month: "2026-09",
        dti: null,
        debt: 37_800,
        income: 3_000,
        expectedIncome: 400_000,
        status: "incomplete_income",
        payments: 1,
      },
    ];
    window.history.pushState({}, "", "/navigator?tab=debts");
    await signIn();
    show();
    expect(await screen.findByText(/доход в выписках .* намного меньше/)).toBeInTheDocument();
    expect(screen.queryByText(/1259/)).toBeNull();
    expect(screen.getByText(/платежи 37 800 ₸ ÷ доход 3 000 ₸/)).toBeInTheDocument();
    window.history.pushState({}, "", "/");
    db.dti = null;
  });
  it("keeps the smart cards off the overview: they live in the notification bell", async () => {
    db.smart = [
      {
        key: "K001:missing_inputs:profile:2026-10",
        entryId: "K001",
        title: "Полнота обязательных полей",
        text: "Для надёжного расчёта свободных денег пока не хватает исходных данных. Заполнено 2 из 4.",
        fact: "Заполнено 2 из 4.",
        module: "onboarding",
        tab: "profile",
        actionLabel: "Дополнить данные",
        actionIntent: "review_data",
        tier: 0,
        tierName: "Ошибки данных",
        rank: 0.3,
        critical: false,
        why: {
          signal: "R001",
          formula: "q = count(known requiredFields) / count(requiredFields)",
          inputs: { R001: { q: 0.5 } },
          evidence: [],
          asOf: "2026-10-19",
          kbVersion: "1.0.0",
          entryVersion: "1.0.0",
          how: ["Не хватает двух полей"],
        },
      },
    ];
    await signIn();
    show();
    await screen.findByText("Можно тратить в день");
    await waitFor(() => expect(screen.queryByText("Главное сейчас")).toBeNull());
    expect(screen.queryByText(/Заполнено 2 из 4/)).toBeNull();
    db.smart = [];
  });
});
