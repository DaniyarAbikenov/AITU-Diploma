import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { accounts, db } from "@/shared/api/mock";
import { signIn, signOut } from "@/shared/lib/auth";
import { choose } from "@/test/choose";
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
async function open(tab?: string) {
  await signIn("mock@example.com");
  // «Платежи и доходы» is a view of the plan: it is reached by its address, as an old profile link is
  if (tab === "Платежи и доходы") window.history.replaceState(null, "", "/navigator?tab=payments");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
  if (tab) fireEvent.click(screen.getAllByRole("button", { name: new RegExp(tab) })[0]);
  // the profile has four sections; the money settings these tests use are in «Финансовые параметры»
  if (tab === "Профиль") fireEvent.click(await screen.findByRole("tab", { name: "Финансы" }));
}
const panel = (el: HTMLElement) => el.closest("section") as HTMLElement;

beforeEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("confirm", () => true);
  signOut();
  db.needs = [];
  delete db.me.pinnedToday;
  db.me.essentialExpenses = null;
  db.me.plannedIncome = null;
  db.setAside = null;
  db.allocationRules = [];
  db.incomeAllocations = { proposals: [], confirmed: [] };
  accounts.forEach((a) =>
    Object.assign(a, {
      kind: "current",
      confirmed: true,
      balanceKnown: true,
    }),
  );
});

describe("money plan on the overview and in Plan", () => {
  it("says where the needs come from while they are not stated, and takes them off once entered", async () => {
    await open();
    expect(await screen.findByText(/Нужды не указаны/)).toBeInTheDocument();
    expect(screen.queryByText(/^Нужды до/)).toBeNull();
    cleanup();
    db.needs = [
      {
        id: "n1",
        name: "Еда",
        amount: 5_000,
        period: "day",
        coveredBy: null,
        skipped: false,
        perDay: 5_000,
        perMonth: 155_000,
      },
    ];
    await open();
    expect(await screen.findByText("Лимит трат")).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: /из них на нужды/ }));
    expect(screen.getByRole("dialog")).toHaveTextContent("5 000 ₸ в день");
    expect(screen.queryByText(/Нужды не указаны/)).toBeNull();
    expect(screen.queryByText(/^−0/)).toBeNull();
  });
  it("marks out-of-date data once, in the header, and not at all while it is fresh", async () => {
    accounts.forEach((a) => (a.balanceAsOf = "2026-10-01"));
    await open();
    await screen.findByText(/Нужды не указаны/);
    expect(screen.getAllByText(/данные до 1 октября/)).toHaveLength(1);
    expect(screen.queryByText("предварительно")).toBeNull();
    cleanup();
    window.history.replaceState(null, "", "/");
    db.me.pinnedToday = "2026-10-19";
    accounts.forEach((a) => (a.balanceAsOf = "2026-10-19"));
    await open();
    await screen.findByText(/Нужды не указаны/);
    expect(screen.queryByText(/данные до/)).toBeNull();
  });
  it("shows only the money on the accounts, without property", async () => {
    const before = accounts.map((a) => ({ balance: a.balance, current: a.currentBalance }));
    accounts.forEach((a, i) =>
      Object.assign(a, { balance: i ? 0 : 25_290, currentBalance: i ? 0 : 25_290 }),
    );
    db.assets = [{ id: "as1", kind: "property", name: "Квартира", value: 8_500_000 } as never];
    try {
      await open();
      const block = await waitFor(() => {
        const el = document.querySelector<HTMLElement>('[data-tour="indicator-accounts"]')!;
        expect(el.textContent).toMatch(/25 290/);
        return el;
      });
      const head = block.querySelector(".nv-indicator-line")!;
      expect(head.textContent).toBe("Деньги на счетах25 290 ₸");
      expect(block.textContent).not.toMatch(/мущество/);
    } finally {
      db.assets = [];
      accounts.forEach((a, i) =>
        Object.assign(a, { balance: before[i].balance, currentBalance: before[i].current }),
      );
    }
  });
  it("shows what to set aside only as a proposal", async () => {
    db.setAside = {
      amount: 50_000,
      free: 50_000,
      missing: [],
      items: [{ type: "reserve", id: null, name: "Резерв", amount: 50_000 }],
      days: 35,
      hasTargets: true,
    };
    await open("План");
    fireEvent.click(await screen.findByRole("button", { name: "Посмотреть распределение" }));
    expect(screen.getByText(/Отложить в резерв: Резерв/)).toBeInTheDocument();
  });
  it("names the missing inputs instead of proposing a number", async () => {
    await open("План");
    expect(await screen.findByText(/не хватает: ежедневных потребностей/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Посмотреть распределение" })).toBeNull();
  });
  it("shows everyday spending as a fact next to the need, with the way it is computed", async () => {
    db.needs = [
      {
        id: "n1",
        name: "Еда",
        amount: 5_000,
        period: "day",
        coveredBy: null,
        skipped: false,
        perDay: 5_000,
        perMonth: 155_000,
      },
    ];
    await open("План");
    const p = within(panel(await screen.findByText("Повседневные траты в день")));
    expect(p.getByText(/По выпискам\. Вы указывали 5\s000 ₸/)).toBeInTheDocument();
    expect(p.getByText(/≈ 7\s200 ₸ в день/)).toBeInTheDocument();
    expect(p.getByText(/данные есть за 16 из 19 дн/)).toBeInTheDocument();
    expect(p.getByText(/С валютных счетов 4\s500 ₸/)).toBeInTheDocument();
    expect(screen.queryByText("Темп в день")).toBeNull();
  });
  it("asks before splitting a payout", async () => {
    db.incomeAllocations.proposals = [
      {
        transactionId: "t1",
        date: "2026-10-20",
        name: "Зарплата",
        amount: 400_000,
        items: [{ type: "tax", id: null, name: "Налог", amount: 12_000 }],
        left: 388_000,
      },
    ];
    accounts[0].balanceSource = "statement"; // proposals are offered only after a statement is imported
    await open();
    fireEvent.click(await screen.findByRole("button", { name: "Подтвердить распределение" }));
    await waitFor(() => expect(db.incomeAllocations.proposals).toHaveLength(0));
  });
});

describe("needs and rules in «Платежи и доходы»", () => {
  it("applies the suggested everyday need only by the button", async () => {
    await open("Платежи и доходы");
    const button = await screen.findByRole("button", { name: /Добавить как/ });
    expect(db.needs).toHaveLength(0);
    fireEvent.click(button);
    await waitFor(() => expect(db.needs).toMatchObject([{ amount: 8_000, period: "day" }]));
  });
  it("converts a need between a day and a month by the days of the month", async () => {
    await open("Платежи и доходы");
    fireEvent.click(await screen.findByRole("button", { name: /Добавить потребность/ }));
    const p = within(panel(screen.getByText("Ежедневные потребности")));
    fireEvent.change(p.getByLabelText("Сумма, ₸"), { target: { value: "5000" } });
    expect(p.getByText(/155\s000 ₸ в месяц/)).toBeInTheDocument(); // October: 31 days
    choose(p.getByLabelText("Период"), "month");
    fireEvent.change(p.getByLabelText("Сумма, ₸"), { target: { value: "62000" } });
    expect(p.getByText(/2\s000 ₸ в день/)).toBeInTheDocument();
  });
  it("adds a payout rule", async () => {
    await open("Платежи и доходы");
    fireEvent.click(await screen.findByRole("button", { name: /Добавить правило/ }));
    const p = within(panel(screen.getByText("Что делать с каждой зарплатой")));
    fireEvent.change(p.getByLabelText("Значение"), { target: { value: "3" } });
    fireEvent.click(p.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.allocationRules).toMatchObject([{ kind: "tax", mode: "percent", value: 3 }]),
    );
  });
});

describe("essential expenses are computed", () => {
  const block = async () =>
    within(await screen.findByRole("region", { name: "Обязательные расходы в месяц" }));
  it("shows the items, takes a manual value as an override and returns to the automatic one", async () => {
    db.needs = [
      {
        id: "n1",
        name: "Питание",
        amount: 5_000,
        period: "day",
        coveredBy: null,
        skipped: false,
        perDay: 5_000,
        perMonth: 155_000,
      },
    ];
    await open("Платежи и доходы");
    const b = await block();
    expect(b.getByText(/рассчитано автоматически/)).toBeInTheDocument();
    expect(b.getByText(/5\s000 ₸ × (28|29|30|31) дн\./)).toBeInTheDocument();
    fireEvent.click(b.getByRole("button", { name: "Указать вручную" }));
    fireEvent.change(b.getByLabelText(/вручную/), { target: { value: "400000" } });
    fireEvent.click(b.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(db.me.essentialExpenses).toBe(400_000));
    fireEvent.click(await b.findByRole("button", { name: "Вернуть автоматический расчёт" }));
    await waitFor(() => expect(db.me.essentialExpenses).toBeNull());
  });
  it("says that only payments are known instead of passing a partial sum off as the whole", async () => {
    db.obligations[0].confirmed = true;
    await open("Платежи и доходы");
    const b = await block();
    expect(b.getByText(/Учтены только платежи/)).toBeInTheDocument();
    expect(b.getByText(/посчитана только часть/)).toBeInTheDocument();
  });
});

describe("old profile addresses", () => {
  it("open the new place of a moved block", async () => {
    window.history.replaceState(null, "", "/navigator?tab=profile#needs");
    await open();
    expect(await screen.findByText("Ежедневные потребности")).toBeInTheDocument();
    expect(window.location.search).toBe("?tab=payments");
    expect(window.location.hash).toBe("");
  });
  it("leave the profile in the profile for accounts", async () => {
    window.history.replaceState(null, "", "/navigator?tab=profile&section=finance");
    await open();
    expect(await screen.findByText("Ваши счета")).toBeInTheDocument();
    expect(screen.queryByText("Ежедневные потребности")).toBeNull();
  });
});
