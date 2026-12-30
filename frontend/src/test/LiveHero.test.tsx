import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { api } from "@/shared/api/client";
import * as mock from "@/shared/api/mock";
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

describe("the limit on the overview", () => {
  const hero = () => document.querySelector<HTMLElement>(".nv-hero")!;
  const setup = async () => {
    const before = db.income.map((i) => ({ ...i }));
    db.income.forEach((i) =>
      Object.assign(i, { confirmed: true, rejected: false, dayOfMonth: 22 }),
    );
    db.needs = [
      {
        id: "n1",
        name: "Еда",
        amount: 1_000,
        period: "day",
        coveredBy: null,
        skipped: false,
        perDay: 1_000,
        perMonth: 31_000,
      },
    ];
    await open();
    await screen.findByText("Можно тратить в день");
    return () => db.income.forEach((i, n) => Object.assign(i, before[n]));
  };
  const close = () => fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });

  it("states the term once, without repeating the payday, and opens every part by a click", async () => {
    const restore = await setup();
    try {
      expect(hero().textContent!.match(/3 дня/g)).toHaveLength(1);
      // the payday is the last point of the line, the period only says how long
      expect(hero()).toHaveTextContent("до 21 окт");
      const open_ = (name: RegExp) => fireEvent.click(within(hero()).getByRole("button", { name }));
      open_(/на счетах/);
      expect(screen.getByRole("dialog")).toHaveTextContent("Не входят");
      expect(screen.getByRole("dialog")).toHaveTextContent("Kaspi");
      close();
      expect(screen.queryByRole("dialog")).toBeNull();
      open_(/платежей/);
      expect(screen.getByRole("dialog").textContent).toMatch(/Платежей в этом сроке нет|Итого/);
      close();
      open_(/из них на повседневные траты/);
      expect(screen.getByRole("dialog")).toHaveTextContent("Еда");
      close();
      open_(/свободно сверх повседневных трат/);
      expect(screen.getByRole("dialog")).toHaveTextContent("Остаётся в день");
      close();
      expect(
        within(hero())
          .getAllByRole("link")
          .some((a) => a.getAttribute("href")?.includes("n=safe_daily")),
      ).toBe(true);
    } finally {
      restore();
    }
  });

  const withMode = (patch: object) => {
    const real = mock.moneyPlan();
    return vi
      .spyOn(mock, "moneyPlan")
      .mockReturnValue({ ...real, plan: { ...real.plan!, ...patch } } as never);
  };

  it("asks what happened to a payout that did not come, and sends the answer", async () => {
    const spy = withMode({
      late: [{ id: "i1", name: "Зарплата", date: "2026-10-05", amount: 400_000 }],
      tags: ["income_late"],
      message: {
        id: "income_late",
        tag: "income_late",
        title: "Доход не пришёл",
        text: "Что с ней?",
        action: { label: "Уточнить доход", target: "payments#incomes" },
        disclaimer: null,
      },
    });
    const post = vi.spyOn(api, "answerLate");
    const restore = await setup();
    try {
      const click = (name: string) => fireEvent.click(within(hero()).getByRole("button", { name }));
      expect(within(hero()).queryByRole("button", { name: "Уточнить доход" })).toBeNull();
      click("Уже пришла");
      expect(screen.getByRole("dialog")).toHaveTextContent("Выбрать из операций");
      close();
      click("Задерживается");
      expect(screen.getByRole("dialog")).toHaveTextContent("Когда ждёте этот доход?");
      close();
      vi.stubGlobal("confirm", () => false);
      click("Больше не придёт");
      await Promise.resolve();
      expect(post).not.toHaveBeenCalled(); // asked first
      vi.stubGlobal("confirm", () => true);
      click("Больше не придёт");
      await waitFor(() =>
        expect(post).toHaveBeenCalledWith("i1", { period: "2026-10-05", answer: "ended" }),
      );
    } finally {
      restore();
      spy.mockRestore();
      post.mockRestore();
    }
  });

  it("a windfall waits for a decision made by one button", async () => {
    const spy = withMode({
      windfall: { id: "t1", held: 140_000, include: false },
      tags: ["windfall"],
      message: {
        id: "windfall",
        tag: "windfall",
        title: "Пришла разовая сумма",
        text: "Часть отложена.",
        action: { label: "Открыть цели", target: "goals" },
        disclaimer: null,
      },
    });
    const put = vi.spyOn(api, "setWindfall");
    const restore = await setup();
    try {
      fireEvent.click(within(hero()).getByRole("button", { name: "Учесть всё в сумме на день" }));
      await waitFor(() => expect(put).toHaveBeenCalledWith("t1", true));
    } finally {
      restore();
      spy.mockRestore();
      put.mockRestore();
    }
  });

  it("the decision about a windfall can be taken back even when another message is shown", async () => {
    const spy = withMode({ windfall: { id: "t1", held: 0, include: true } });
    const put = vi.spyOn(api, "setWindfall");
    const restore = await setup();
    try {
      fireEvent.click(within(hero()).getByRole("button", { name: /на счетах/ }));
      fireEvent.click(screen.getByRole("button", { name: "Отложить часть разовой суммы" }));
      await waitFor(() => expect(put).toHaveBeenCalledWith("t1", false));
    } finally {
      restore();
      spy.mockRestore();
      put.mockRestore();
    }
  });

  it("shows the needs and what is missing for the payments, with the order of the payments", async () => {
    const spy = withMode({
      mode: "needs",
      limitDaily: 2_000,
      safeDaily: 0,
      freeDaily: 0,
      incoming: [],
      tightDay: 0,
      tightLeft: 0,
      tightPayments: 0,
      tightNeeds: 0,
      tightIncome: 0,
      needsDaily: 2_000,
      deficit: 90_000,
      committed: 280_000,
      paymentsCover: 190_000,
      paymentOrder: [
        { date: "2026-10-25", name: "Аренда", amount: 150_000, level: 1, covered: true },
        { date: "2026-10-22", name: "Кредит", amount: 130_000, level: 3, covered: false },
      ],
    });
    try {
      await open();
      await screen.findByText("в день, только на повседневные траты");
      expect(hero()).toHaveTextContent(/2\s000 ₸ в день, только на повседневные траты/);
      fireEvent.click(within(hero()).getByRole("button", { name: /не хватает на платежи/ }));
      const text = screen.getByRole("dialog").textContent!;
      expect(text.indexOf("Аренда")).toBeLessThan(text.indexOf("Кредит"));
      expect(text).toMatch(/190\s000 ₸ из 280\s000 ₸/);
    } finally {
      spy.mockRestore();
    }
  });

  it("shows days instead of a daily figure when the money does not cover the needs", async () => {
    const spy = withMode({
      mode: "survival",
      limitDaily: 1_333,
      safeDaily: 0,
      freeDaily: 0,
      incoming: [],
      tightDay: 0,
      tightLeft: 0,
      tightPayments: 0,
      tightNeeds: 0,
      tightIncome: 0,
      needsDaily: 2_000,
      deficit: 35_000,
      runwayDays: 12,
    });
    try {
      await open();
      await screen.findByText("хватит денег");
      expect(hero()).toHaveTextContent("12 дней хватит денег");
      expect(hero()).toHaveTextContent(/чтобы дотянуть до.*1\s333 ₸/);
    } finally {
      spy.mockRestore();
    }
  });

  it("says one message of the server with its step instead of the red line", async () => {
    const spy = withMode({
      mode: "survival",
      deficit: 35_000,
      runwayDays: 12,
      message: {
        id: "income_late_survival",
        tag: "income_late",
        title: "Доход не пришёл",
        text: "Она задерживается или больше не придёт?",
        action: { label: "Уточнить доход", target: "payments#incomes" },
        disclaimer: "Расчёт приблизительный.",
      },
    });
    try {
      await open();
      await screen.findByText("Доход не пришёл");
      expect(screen.getByRole("heading", { name: "На сколько хватит денег" })).toBeInTheDocument();
      expect(hero().querySelector(".nv-hero-alert")).toBeNull();
      expect(hero()).toHaveTextContent("Расчёт приблизительный.");
    } finally {
      spy.mockRestore();
    }
  });
});
