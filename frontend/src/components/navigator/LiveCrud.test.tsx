import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "./Navigator";
import { api } from "@/api/client";
import { accounts, db } from "@/api/mock";
import { signIn, signOut } from "@/lib/auth";
import { todayIn } from "@/lib/safe-to-spend";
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
async function open(tab?: string) {
  await signIn("mock@example.com");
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
  if (tab === "Профиль")
    fireEvent.click(await screen.findByRole("tab", { name: "Финансовые параметры" }));
}
const dialog = () => screen.getByRole("dialog");
const planNav = () => within(screen.getByRole("navigation", { name: "Разделы плана" }));
/** "Plan → Payments and incomes", where the lists are edited. */
async function openPayments() {
  await open("План");
  fireEvent.click(planNav().getByRole("button", { name: "Платежи и доходы" }));
}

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
});

describe("manual operations", () => {
  it("validates the amount and saves only after the server answers", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Добавить операцию" }));
    const d = within(dialog());
    fireEvent.change(d.getByLabelText("Описание"), { target: { value: "Рынок" } });
    fireEvent.change(d.getByLabelText("Сумма (в валюте счёта)"), { target: { value: "0" } });
    fireEvent.submit(d.getByLabelText("Сумма (в валюте счёта)").closest("form")!);
    expect(await d.findByRole("alert")).toHaveTextContent("больше нуля");
    fireEvent.change(d.getByLabelText("Сумма (в валюте счёта)"), { target: { value: "4500" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    expect(await screen.findByText("Успешно сохранено")).toBeInTheDocument();
    expect(db.transactions[0]).toMatchObject({
      merchant: "Рынок",
      amount: -4500,
      source: "manual",
    });
  });
  it("keeps the input and shows no success when the network fails", async () => {
    vi.spyOn(api, "createTx").mockRejectedValue(new Error("Сеть недоступна"));
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Добавить операцию" }));
    const d = within(dialog());
    fireEvent.change(d.getByLabelText("Описание"), { target: { value: "Такси" } });
    fireEvent.change(d.getByLabelText("Сумма (в валюте счёта)"), { target: { value: "1200" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    expect(await d.findByRole("alert")).toHaveTextContent("Сеть недоступна");
    expect(d.getByLabelText("Описание")).toHaveValue("Такси");
    expect(screen.queryByText("Успешно сохранено")).toBeNull();
  });
});

describe("obligations and planned items", () => {
  it("shows the rate only for a credit, the debt only for a credit or installment, and sums utility parts", async () => {
    await openPayments();
    fireEvent.click((await screen.findAllByRole("button", { name: "Добавить платёж" }))[0]);
    const d = within(dialog());
    const kind = d.getByLabelText("Тип");
    expect(Array.from((kind as HTMLSelectElement).options).map((o) => o.text)).toContain("Налоги");
    const rate = () => d.queryByLabelText("Ставка по долгу, % в год (если известна)");
    const debt = () => d.queryByLabelText("Остаток долга, ₸ (если известен)");
    fireEvent.change(kind, { target: { value: "rent" } });
    expect([rate(), debt()]).toEqual([null, null]);
    fireEvent.change(kind, { target: { value: "installment" } });
    expect([rate(), debt() === null]).toEqual([null, false]);
    fireEvent.change(kind, { target: { value: "credit" } });
    expect(rate()).not.toBeNull();
    expect(debt()).not.toBeNull();
    fireEvent.change(kind, { target: { value: "utility" } });
    fireEvent.change(d.getByLabelText("Название"), { target: { value: "ЖКУ" } });
    fireEvent.click(d.getByRole("button", { name: "Добавить часть" }));
    fireEvent.click(d.getByRole("button", { name: "Добавить часть" }));
    const names = d.getAllByLabelText("Название (интернет, вода, свет)");
    const sums = d.getAllByLabelText("Сумма части, ₸");
    fireEvent.change(names[0], { target: { value: "Интернет" } });
    fireEvent.change(sums[0], { target: { value: "5000" } });
    fireEvent.change(names[1], { target: { value: "Свет" } });
    fireEvent.change(sums[1], { target: { value: "7 500" } });
    expect(sums[1]).toHaveValue("7 500");
    fireEvent.change(d.getByLabelText("День месяца"), { target: { value: "10" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.name === "ЖКУ")).toMatchObject({
        amount: 12500,
        subItems: [
          { name: "Интернет", amount: 5000 },
          { name: "Свет", amount: 7500 },
        ],
      }),
    );
  });

  it("adds, edits and deletes a monthly obligation", async () => {
    await openPayments();
    fireEvent.click((await screen.findAllByRole("button", { name: "Добавить платёж" }))[0]);
    let d = within(dialog());
    fireEvent.change(d.getByLabelText("Название"), { target: { value: "Интернет" } });
    fireEvent.change(d.getByLabelText("Сумма, ₸"), { target: { value: "9000" } });
    fireEvent.change(d.getByLabelText("День месяца"), { target: { value: "31" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    const rowOf = async (text: string) =>
      (await screen.findAllByText(text))
        .map((e) => e.closest(".nav-live-row"))
        .find(Boolean) as HTMLElement;
    const row = await rowOf("Интернет");
    expect(db.obligations.find((o) => o.name === "Интернет")).toMatchObject({
      amount: 9000,
      dayOfMonth: 31,
    });
    // editing keeps the amount; a new amount is given from a month, so the past stays as it was
    fireEvent.click(within(row).getByRole("button", { name: "Изменить" }));
    d = within(dialog());
    expect(d.queryByLabelText("Сумма, ₸")).toBeNull();
    fireEvent.click(d.getByRole("button", { name: "Close" }));
    fireEvent.click(
      within(await rowOf("Интернет")).getByRole("button", { name: "Изменить сумму" }),
    );
    d = within(dialog());
    fireEvent.change(d.getByLabelText("Новая сумма в месяц, ₸"), { target: { value: "9900" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.name === "Интернет")).toMatchObject({
        amount: 9900,
        baseAmount: 9000,
      }),
    );
    fireEvent.click(within(await rowOf("Интернет")).getByRole("button", { name: "Закрыть" }));
    d = within(dialog());
    fireEvent.change(d.getByLabelText("Последний месяц, в котором ещё платим"), {
      target: { value: "2099-01" },
    });
    fireEvent.click(d.getByRole("button", { name: "Закрыть платёж" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.name === "Интернет")?.endsAt).toBe("2099-01"),
    );
    // an end that is still ahead is a term, which can be moved or removed
    fireEvent.click(
      await within(await rowOf("Интернет")).findByRole("button", { name: "Изменить срок" }),
    );
    fireEvent.click(within(dialog()).getByRole("button", { name: "Убрать дату окончания" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.name === "Интернет")?.endsAt).toBeNull(),
    );
    fireEvent.click(within(await rowOf("Интернет")).getByRole("button", { name: "Удалить" }));
    await waitFor(() => expect(db.obligations.some((o) => o.name === "Интернет")).toBe(false));
  });
  it("leads from the month plan to the one list of payments", async () => {
    await open("План");
    const block = await screen.findByRole("region", { name: "Обязательные расходы" });
    expect(within(block).getByText(/Появился новый кредит/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Изменить сумму" })).toBeNull();
    fireEvent.click(within(block).getByRole("button", { name: "Платежи и доходы" }));
    expect(screen.getAllByRole("button", { name: "Изменить сумму" }).length).toBeGreaterThan(0);
    fireEvent.click(screen.getAllByRole("button", { name: "Добавить платёж" })[0]);
    expect(within(dialog()).getByLabelText("Первый месяц платежа")).toHaveValue(
      todayIn().slice(0, 7),
    );
  });
  it("keeps no list of payments and no link to them in Профиль", async () => {
    await open("Профиль");
    expect(await screen.findByText("Ваши счета")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Платежи и доходы" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Добавить платёж" })).toBeNull();
  });
  it.each(["Долги"])("keeps no second list of payments in %s", async (where) => {
    if (where === "Долги") {
      await open("План");
      fireEvent.click(planNav().getByRole("button", { name: "Ещё" }));
      fireEvent.click(planNav().getByRole("button", { name: where }));
    } else await open(where);
    const link = (await screen.findAllByRole("button", { name: "Платежи и доходы" })).at(-1)!;
    expect(screen.queryByRole("button", { name: "Добавить платёж" })).toBeNull();
    fireEvent.click(link);
    expect(
      (await screen.findAllByRole("button", { name: "Добавить платёж" })).length,
    ).toBeGreaterThan(0);
  });
  it("links operations to a payment by picking one or by masks: search, add, reject, edit, delete", async () => {
    const slow = { timeout: 4000 };
    const tx = {
      ...db.transactions[0],
      id: "kt1",
      merchant: "Услуги Қазақтелеком по лицевому счету",
      amount: -8000,
      voided: false,
    };
    db.transactions.unshift(tx);
    db.obligations.push({
      id: "net",
      name: "Домашний интернет",
      kind: "utility",
      amount: 8000,
      dayOfMonth: 25,
      confirmed: true,
    });
    await openPayments();
    const row = (await screen.findAllByText("Домашний интернет"))
      .map((e) => e.closest(".nav-live-row"))
      .find(Boolean) as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Привязка" }));
    const r = within(dialog());
    // first way: an operation that already happened
    fireEvent.change(r.getByLabelText("Поиск по операциям"), { target: { value: "қазақ*счету" } });
    expect(await r.findByText("Подходит операций: 1.", {}, slow)).toBeInTheDocument();
    fireEvent.click(r.getByRole("button", { name: "Привязать" }));
    fireEvent.click(await r.findByRole("button", { name: "Отвязать" }, slow));
    await r.findByRole("button", { name: "Привязать" }, slow);
    fireEvent.click(r.getByRole("button", { name: "Взять как маску" }));
    expect(r.getByLabelText("Новая маска")).toHaveValue("Услуги Қазақтелеком по лицевому счету");
    // second way: a mask
    const input = await r.findByLabelText("Новая маска");
    fireEvent.change(input, { target: { value: "аб" } });
    expect(r.getByText("Введите минимум 3 буквы или цифры.")).toBeInTheDocument();
    expect(r.getByRole("button", { name: "Добавить маску" })).toBeDisabled();
    fireEvent.change(input, { target: { value: "ҚАЗАҚТЕЛЕКОМ*счету" } });
    expect(await r.findByText("Подходит операций: 1.")).toBeInTheDocument();
    fireEvent.click(r.getByRole("button", { name: "Добавить маску" }));
    fireEvent.click(await r.findByRole("button", { name: "Не тот платёж" }, slow));
    fireEvent.click(await r.findByRole("button", { name: "Вернуть" }, slow));
    await r.findByRole("button", { name: "Не тот платёж" }, slow);
    fireEvent.click(r.getByRole("button", { name: "Изменить маску" }));
    fireEvent.change(r.getByLabelText("Маска"), { target: { value: "лицевому" } });
    fireEvent.click(r.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.id === "net")?.matchRules).toMatchObject([
        { pattern: "лицевому" },
      ]),
    );
    fireEvent.click(await r.findByRole("button", { name: "Удалить маску" }, slow));
    await waitFor(() => expect(db.obligations.find((o) => o.id === "net")?.matchRules).toEqual([]));
    db.obligations = db.obligations.filter((o) => o.id !== "net");
    db.transactions = db.transactions.filter((x) => x.id !== "kt1");
  }, 20_000);
  it("links an income operation to a payout and shows it on the payout", async () => {
    const slow = { timeout: 4000 };
    db.transactions.unshift({
      ...db.transactions[0],
      id: "pay1",
      merchant: "ТОО Ромашка перевод заработной платы",
      amount: 250_000,
      voided: false,
      internal: false,
    });
    await openPayments();
    const row = (await screen.findAllByText("Аванс — ТОО «Технодом»"))
      .map((e) => e.closest(".nav-live-row"))
      .find(Boolean) as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Поступления" }));
    const r = within(dialog());
    fireEvent.change(r.getByLabelText("Поиск по поступлениям"), { target: { value: "ромашка" } });
    expect(await r.findByText("Подходит операций: 1.", {}, slow)).toBeInTheDocument();
    fireEvent.click(r.getByRole("button", { name: "Это эта выплата" }));
    await waitFor(() =>
      expect(db.income.find((i) => i.id === "i2")?.receipts?.[0]?.transactionId).toBe("pay1"),
    );
    expect(await r.findByText(/пришло .*250\s000 ₸ · ТОО Ромашка/, {}, slow)).toBeInTheDocument();
    fireEvent.click(r.getAllByRole("button", { name: "Отвязать" })[0]);
    await waitFor(() => expect(db.income.find((i) => i.id === "i2")?.receipts).toEqual([]));
    db.transactions = db.transactions.filter((x) => x.id !== "pay1");
  }, 20_000);
  it("maps savings top-ups to spending: a flag on the account and a mask of the description", async () => {
    const slow = { timeout: 4000 };
    accounts.push({
      id: "sav1",
      bank: "Halyk Bank",
      name: "Копилка",
      currency: "KZT",
      balance: 0,
      kind: "savings",
      confirmed: true,
    });
    await open("Профиль");
    fireEvent.click(
      await screen.findByLabelText("Пополнения этого счёта считать тратой: Копилка", {}, slow),
    );
    await waitFor(() => expect(accounts.find((a) => a.id === "sav1")?.countTopups).toBe(true));
    fireEvent.change(screen.getByLabelText("Маска пополнения"), {
      target: { value: "отбасы*депозит" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Добавить маску" }));
    expect(await screen.findByText("отбасы*депозит", {}, slow)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Удалить маску" }));
    await waitFor(() => expect(screen.queryByText("отбасы*депозит")).not.toBeInTheDocument(), slow);
    accounts.splice(
      accounts.findIndex((a) => a.id === "sav1"),
      1,
    );
  }, 20_000);
  it("marks a payment paid by hand and finds unpaid payments of past months", async () => {
    const slow = { timeout: 4000 };
    vi.spyOn(window, "confirm").mockReturnValue(true);
    db.obligations.push({
      id: "gym",
      name: "Абонемент в зал",
      kind: "subscription",
      amount: 15_000,
      dayOfMonth: 2,
      confirmed: true,
    });
    const gym = () => db.obligations.find((o) => o.id === "gym")!;
    await openPayments();
    const row = async () =>
      (await screen.findAllByText("Абонемент в зал"))
        .map((e) => e.closest(".nav-live-row"))
        .find(Boolean) as HTMLElement;
    fireEvent.click(within(await row()).getByRole("button", { name: "Отметить оплаченным" }));
    await waitFor(() => expect(gym().markedPaid).toHaveLength(1), slow);
    fireEvent.click(await screen.findByRole("button", { name: "Снять отметку" }, slow));
    await waitFor(() => expect(gym().markedPaid).toHaveLength(0), slow);

    fireEvent.click(screen.getByRole("button", { name: "Прошлые месяцы" }));
    const d = within(dialog());
    const item = async () =>
      (await d.findAllByText("Абонемент в зал", {}, slow))[0].closest("li") as HTMLElement;
    expect(within(await item()).getByText("Оплата не найдена")).toBeInTheDocument();
    const before = d.getAllByText("Абонемент в зал").length;
    fireEvent.click(within(await item()).getByRole("button", { name: "Отметить оплаченным" }));
    await waitFor(() => expect(d.getAllByText("Абонемент в зал")).toHaveLength(before - 1), slow);
    db.obligations = db.obligations.filter((o) => o.id !== "gym");
  }, 20_000);
  it("plans a one-off expense and pays it partly", async () => {
    await openPayments();
    fireEvent.click(
      (await screen.findAllByRole("button", { name: "Добавить плановую статью" }))[0],
    );
    const d = within(dialog());
    fireEvent.change(d.getByLabelText("Название"), { target: { value: "Взнос за магистратуру" } });
    fireEvent.change(d.getByLabelText("Сумма, ₸"), { target: { value: "300000" } });
    fireEvent.change(d.getByLabelText("Дата"), { target: { value: "2026-12-10" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    // the calendar lists the item too when its month is the current one
    const row = (await screen.findAllByText("Взнос за магистратуру"))
      .map((x) => x.closest<HTMLElement>(".nav-live-row"))
      .find(Boolean) as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Отметить оплату" }));
    const pay = within(dialog());
    fireEvent.change(pay.getByLabelText("Сумма оплаты, ₸"), { target: { value: "100000" } });
    fireEvent.click(pay.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.planned.find((p) => p.name === "Взнос за магистратуру")).toMatchObject({
        status: "partial",
        left: 200000,
      }),
    );
    expect(await screen.findByText("Оплачено частично")).toBeInTheDocument();
  });
});

describe("foreign-currency accounts", () => {
  it("adds a USD account and shows its tenge equivalent with the NBK rate date", async () => {
    await open("Профиль");
    fireEvent.click(await screen.findByRole("button", { name: /Добавить вручную/ }));
    fireEvent.change(screen.getByLabelText("Банк или место хранения"), {
      target: { value: "Freedom Bank" },
    });
    fireEvent.change(screen.getByLabelText("Название счёта"), { target: { value: "Долларовый" } });
    const form = screen.getByLabelText("Название счёта").closest("form")!;
    fireEvent.change(within(form).getByLabelText("Валюта счёта"), { target: { value: "USD" } });
    fireEvent.change(within(form).getByLabelText("Сумма (в валюте счёта)"), {
      target: { value: "1000" },
    });
    fireEvent.click(within(form).getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(accounts.find((a) => a.name === "Долларовый")).toMatchObject({
        currency: "USD",
        balance: 1000,
      }),
    );
    expect(await screen.findByText(/≈ 452 590 ₸ по курсу НБ РК/)).toBeInTheDocument();
  });
  it("converts in the Macro tab", async () => {
    await open("План");
    fireEvent.click(planNav().getByRole("button", { name: "Ещё" }));
    fireEvent.click(planNav().getByRole("button", { name: "Цены и курс" }));
    expect(await screen.findByText(/Результат: 45 259 ₸/)).toBeInTheDocument();
  });
});

describe("account cards", () => {
  it("shows two cards, opens one context and returns to the cards after saving", async () => {
    await open("Профиль");
    expect(await screen.findByRole("button", { name: /Загрузить/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Добавить вручную/ }));
    // the other card is not shown while one context is open
    expect(screen.queryByRole("button", { name: /Загрузить/ })).toBeNull();
    fireEvent.change(screen.getByLabelText("Банк или место хранения"), {
      target: { value: "Наличные" },
    });
    fireEvent.change(screen.getByLabelText("Название счёта"), { target: { value: "Кошелёк" } });
    const form = screen.getByLabelText("Название счёта").closest("form")!;
    fireEvent.change(within(form).getByLabelText("Сумма (в валюте счёта)"), {
      target: { value: "5000" },
    });
    fireEvent.click(within(form).getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(accounts.find((a) => a.name === "Кошелёк")).toBeTruthy());
    expect(await screen.findByRole("button", { name: /Загрузить/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Добавить вручную/ })).toBeInTheDocument();
  });
  it("opens the statement context and goes back without saving", async () => {
    await open("Профиль");
    fireEvent.click(await screen.findByRole("button", { name: /Загрузить/ }));
    expect(screen.queryByRole("button", { name: /Добавить вручную/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Назад" }));
    expect(await screen.findByRole("button", { name: /Добавить вручную/ })).toBeInTheDocument();
  });
  it("edits name, bank and balance of an account in one form", async () => {
    await open("Профиль");
    const name = accounts[0].name;
    fireEvent.click((await screen.findAllByRole("button", { name: /^Изменить$/ }))[0]);
    const form = screen.getByRole("form", { name: new RegExp(`Изменить: ${name}`) });
    fireEvent.change(within(form).getByLabelText("Название счёта"), {
      target: { value: "Переименован" },
    });
    fireEvent.change(within(form).getByLabelText("Банк или место хранения"), {
      target: { value: "Другой банк" },
    });
    fireEvent.change(within(form).getByLabelText("Сумма (в валюте счёта)"), {
      target: { value: "777" },
    });
    fireEvent.click(within(form).getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(accounts.find((a) => a.name === "Переименован")).toMatchObject({
        bank: "Другой банк",
        balance: 777,
      }),
    );
  });
});

describe("deleting an account", () => {
  const snapshot = () => ({
    accounts: structuredClone(accounts),
    transactions: structuredClone(db.transactions),
  });
  const restore = (x: ReturnType<typeof snapshot>) => {
    accounts.splice(0, accounts.length, ...x.accounts);
    db.transactions = x.transactions;
  };
  const removeFirst = async () => {
    await open("Профиль");
    const name = accounts[0].name;
    fireEvent.click((await screen.findAllByRole("button", { name: "Удалить счёт" }))[0]);
    const d = within(await screen.findByRole("dialog"));
    await d.findByText(/У счёта операций:/);
    return { d, name };
  };
  it("keeps the operations without an account when the person chooses so", async () => {
    const before = snapshot();
    try {
      const id = accounts[0].id;
      const n = db.transactions.filter((t) => t.accountId === id).length;
      expect(n).toBeGreaterThan(0);
      const { d, name } = await removeFirst();
      expect(d.getByRole("button", { name: "Удалить счёт" })).toBeDisabled(); // a choice is needed
      fireEvent.click(d.getByLabelText("Оставить операции без счёта"));
      fireEvent.click(d.getByRole("button", { name: "Удалить счёт" }));
      await waitFor(() => expect(accounts.some((a) => a.id === id)).toBe(false));
      expect(db.transactions.filter((t) => t.accountId === null)).toHaveLength(n);
      expect(await screen.findByText(`Операций без счёта: ${n}`, { exact: false })).toBeInTheDocument();
      expect(name).toBeTruthy();
    } finally {
      restore(before);
    }
  });
  it("moves the operations to another account", async () => {
    const before = snapshot();
    try {
      const [from, to] = [accounts[0], accounts.find((a) => a.id !== accounts[0].id && a.currency === accounts[0].currency)!];
      const n = db.transactions.filter((t) => t.accountId === from.id).length;
      const had = db.transactions.filter((t) => t.accountId === to.id).length;
      const { d } = await removeFirst();
      fireEvent.click(d.getByLabelText("Перенести на другой счёт"));
      fireEvent.change(d.getByLabelText("Перенести на счёт"), { target: { value: to.id } });
      fireEvent.click(d.getByRole("button", { name: "Удалить счёт" }));
      await waitFor(() => expect(accounts.some((a) => a.id === from.id)).toBe(false));
      expect(db.transactions.filter((t) => t.accountId === to.id)).toHaveLength(had + n);
    } finally {
      restore(before);
    }
  });
  it("deletes the operations only after the number of them is typed in", async () => {
    const before = snapshot();
    try {
      const id = accounts[0].id;
      const n = db.transactions.filter((t) => t.accountId === id).length;
      const total = db.transactions.length;
      const { d } = await removeFirst();
      fireEvent.click(d.getByLabelText("Удалить вместе со счётом"));
      const go = d.getByRole("button", { name: "Удалить счёт" });
      expect(go).toBeDisabled();
      const field = d.getByLabelText(`Для подтверждения введите число операций: ${n}`);
      fireEvent.change(field, { target: { value: String(n + 1) } });
      expect(go).toBeDisabled();
      expect(d.getByText("Число не совпадает с количеством операций.")).toBeInTheDocument();
      fireEvent.change(field, { target: { value: String(n) } });
      expect(go).toBeEnabled();
      fireEvent.click(go);
      await waitFor(() => expect(accounts.some((a) => a.id === id)).toBe(false));
      expect(db.transactions).toHaveLength(total - n);
    } finally {
      restore(before);
    }
  });
});

describe("transfers between own accounts", () => {
  it("creates both legs once even when the form is submitted twice", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Добавить операцию" }));
    const d = within(dialog());
    fireEvent.change(d.getByLabelText("Тип"), { target: { value: "transfer_own" } });
    fireEvent.change(d.getByLabelText("Сумма (в валюте счёта)"), { target: { value: "50000" } });
    const spy = vi.spyOn(api, "createTransfer");
    const save = d.getByRole("button", { name: "Сохранить" });
    fireEvent.click(save);
    fireEvent.click(save);
    expect(await screen.findByText("Успешно сохранено")).toBeInTheDocument();
    const ids = new Set(spy.mock.calls.map((c) => c[0].requestId));
    expect(ids.size).toBe(1);
    const legs = db.transactions.filter((t) => t.transferGroup?.startsWith("tr-"));
    expect(legs.map((t) => t.amount).sort((a, b) => a - b)).toEqual([-50000, 50000]);
  });
});

describe("statement import", () => {
  it("shows the target account before writing and imports into the chosen one", async () => {
    const spy = vi.spyOn(api, "importStatement");
    await open("Операции");
    fireEvent.click(await screen.findByRole("button", { name: /Импорт выписки/ }));
    const input = screen.getByLabelText("Выбрать файлы") as HTMLInputElement;
    fireEvent.change(input, {
      target: { files: [new File(["%PDF"], "kaspi.pdf", { type: "application/pdf" })] },
    });
    expect(await screen.findByText("Проверьте перед загрузкой")).toBeInTheDocument();
    expect(screen.getByText(/подобран по названию/)).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled(); // nothing is written by the preview
    fireEvent.change(screen.getByLabelText("Это счёт"), { target: { value: "new" } });
    fireEvent.click(screen.getByRole("button", { name: "Загрузить в выбранный счёт" }));
    // no bank is sent: the server detects it from the file
    await waitFor(() => expect(spy).toHaveBeenCalledWith("", expect.any(File), "new"));
  });

  it("reads several files, each with its own account, and imports them with one confirmation", async () => {
    const preview = vi.spyOn(api, "previewStatement");
    const spy = vi.spyOn(api, "importStatement");
    await open("Операции");
    fireEvent.click(await screen.findByRole("button", { name: /Импорт выписки/ }));
    const files = ["card.pdf", "deposit.pdf"].map((n) => new File(["%PDF"], n, { type: "application/pdf" }));
    fireEvent.change(screen.getByLabelText("Выбрать файлы"), { target: { files } });
    expect(await screen.findByRole("button", { name: "Загрузить все (2)" })).toBeInTheDocument();
    expect(preview).toHaveBeenCalledTimes(2);
    expect(screen.getAllByLabelText("Это счёт")).toHaveLength(2);
    fireEvent.change(screen.getAllByLabelText("Это счёт")[1], { target: { value: "new" } });
    expect(spy).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Загрузить все (2)" }));
    await waitFor(() => expect(spy).toHaveBeenCalledTimes(2));
    expect(spy.mock.calls.map((c) => [c[1]?.name, c[2]])).toEqual([
      ["card.pdf", expect.not.stringMatching(/^(new|auto)$/)],
      ["deposit.pdf", "new"],
    ]);
    expect(await screen.findByRole("button", { name: "Загрузить ещё" })).toBeInTheDocument();
  });
});

describe("amount rules", () => {
  it("sets «food 5 000 a day» on an obligation and shows the formula", async () => {
    await openPayments();
    fireEvent.click((await screen.findAllByRole("button", { name: "Добавить платёж" }))[0]);
    const d = within(dialog());
    fireEvent.change(d.getByLabelText("Название"), { target: { value: "Питание" } });
    fireEvent.change(d.getByLabelText("Сумма, ₸"), { target: { value: "150000" } });
    fireEvent.change(d.getByLabelText("День месяца"), { target: { value: "1" } });
    fireEvent.click(d.getByRole("button", { name: "Рассчитывать по правилу" }));
    expect(d.getByLabelText("Сумма, если правило не рассчитается, ₸")).toBeInTheDocument();
    fireEvent.click(d.getByRole("button", { name: "Питание 5 000 ₸ в день" }));
    expect(await d.findByText(/Сейчас: 5000 ₸ × 30 дн\./)).toBeInTheDocument();
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.name === "Питание")?.rule?.kind).toBe("per_day"),
    );
    expect((await screen.findAllByText(/по правилу: 5000 ₸ × 30 дн\./)).length).toBeGreaterThan(0);
  });
  it("shows a formula error instead of saving a wrong amount", async () => {
    await openPayments();
    fireEvent.click(
      (await screen.findAllByRole("button", { name: "Добавить плановую статью" }))[0],
    );
    const d = within(dialog());
    fireEvent.click(d.getByRole("button", { name: "Рассчитывать по правилу" }));
    fireEvent.change(d.getByLabelText("Правило"), { target: { value: "formula" } });
    fireEvent.change(d.getByLabelText("Формула"), { target: { value: "5000 # days" } });
    expect(await d.findByText(/Ошибка в формуле/)).toBeInTheDocument();
  });
});

describe("insight settings", () => {
  it("shows defaults and saves a threshold and an opt-in topic", async () => {
    const { insightSettings } = await import("@/api/mock");
    await open("Профиль");
    expect(await screen.findByText("Настройки подсказок")).toBeInTheDocument();
    expect(screen.getByText("по умолчанию")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Минимальная заметная сумма/), {
      target: { value: "2000" },
    });
    fireEvent.click(screen.getByLabelText("Стоимость покупки в рабочих часах"));
    fireEvent.click(screen.getByRole("button", { name: "Сохранить настройки" }));
    await waitFor(() =>
      expect(insightSettings.thresholds[0]).toMatchObject({ value: 2000, isDefault: false }),
    );
    expect(insightSettings.sensitive[0].enabled).toBe(true);
  });
});

describe("goals", () => {
  it("invests in a goal by a transfer between named accounts or by the user's word, and takes it back", async () => {
    await open("Цели");
    const goal = db.goals[0];
    const before = goal.saved;
    fireEvent.click((await screen.findAllByRole("button", { name: "Вложить" }))[0]);
    let d = within(dialog());
    fireEvent.change(d.getByLabelText("Со счёта (откуда)"), { target: { value: accounts[0].id } });
    fireEvent.change(d.getByLabelText("На счёт (куда)"), { target: { value: accounts[1].id } });
    fireEvent.change(d.getByLabelText("Сколько вложить, ₸"), { target: { value: "7000" } });
    fireEvent.click(d.getByRole("button", { name: "Вложить" }));
    await waitFor(() => expect(goal.saved).toBe(before + 7000));
    expect(goal.contributions?.[0]).toMatchObject({
      fromAccountId: accounts[0].id,
      toAccountId: accounts[1].id,
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click(screen.getAllByRole("button", { name: "Вложить" })[0]);
    d = within(dialog());
    fireEvent.click(d.getByRole("button", { name: "Деньги уже отложены" }));
    expect(d.queryByLabelText("Со счёта (откуда)")).toBeNull();
    fireEvent.change(d.getByLabelText("Сколько вложить, ₸"), { target: { value: "3000" } });
    fireEvent.click(d.getByRole("button", { name: "Вложить" }));
    await waitFor(() => expect(goal.saved).toBe(before + 10_000));
    await screen.findByText("История вложений (2)");
    fireEvent.click(
      (await screen.findAllByRole("button", { name: "Убрать из цели", hidden: true }))[0],
    );
    await waitFor(() => expect(goal.saved).toBe(before + 7000));
  });
});

describe("goal linked to an account", () => {
  it("shows the account balance instead of contributions and unlinks with the last balance", async () => {
    const goal = db.goals[0];
    try {
      await open("Цели");
      const before = (await screen.findAllByRole("button", { name: "Вложить" })).length;
      fireEvent.click(screen.getAllByRole("button", { name: "Привязать к счёту" })[0]);
      fireEvent.change(screen.getByLabelText(/Где лежат деньги/), {
        target: { value: accounts[1].id },
      });
      fireEvent.click(screen.getByRole("button", { name: "Привязать" }));
      await screen.findByText(/Остаток счёта Halyk карта/);
      expect(goal.accountId).toBe(accounts[1].id);
      expect(screen.getAllByRole("button", { name: "Вложить" })).toHaveLength(before - 1);
      expect(screen.getByRole("button", { name: "Открыть счёт" })).toBeTruthy();
      // the same account is not offered to another goal
      fireEvent.click(screen.getAllByRole("button", { name: "Привязать к счёту" })[0]);
      const option = screen.getByRole("option", { name: /Halyk карта/ }) as HTMLOptionElement;
      expect(option.disabled).toBe(true);
      expect(option.textContent).toContain(`уже связан с целью «${goal.name}»`);
      fireEvent.click(screen.getByRole("button", { name: "Отмена" }));
      vi.spyOn(window, "confirm").mockReturnValue(true);
      fireEvent.click(screen.getByRole("button", { name: "Отвязать от счёта" }));
      await waitFor(() => expect(goal.accountId).toBeNull());
      expect(goal.saved).toBe(accounts[1].balance);
    } finally {
      Object.assign(goal, { accountId: null });
    }
  });
});

describe("account for goals", () => {
  it("is offered first in the invest dialog and marked", async () => {
    Object.assign(accounts[0], { forGoals: true });
    try {
      await open("Цели");
      fireEvent.click((await screen.findAllByRole("button", { name: "Вложить" }))[0]);
      const d = within(dialog());
      const to = d.getByLabelText("На счёт (куда)") as HTMLSelectElement;
      expect(to.value).toBe(accounts[0].id);
      expect(to.options[0].textContent).toContain("для целей");
      expect((d.getByLabelText("Со счёта (откуда)") as HTMLSelectElement).value).toBe(
        accounts[1].id,
      );
    } finally {
      Object.assign(accounts[0], { forGoals: false });
    }
  });
});

describe("goal of a transfer", () => {
  it("offers the goal for a new transfer and keeps the choice", async () => {
    await open();
    const goal = db.goals[1] ?? db.goals[0];
    const before = goal.saved;
    fireEvent.click(screen.getByRole("button", { name: "Добавить операцию" }));
    const d = within(dialog());
    expect(d.queryByLabelText("На цель")).toBeNull();
    fireEvent.change(d.getByLabelText("Тип"), { target: { value: "transfer_own" } });
    fireEvent.change(await d.findByLabelText("На цель"), { target: { value: goal.id } });
    fireEvent.change(d.getByLabelText("Сумма (в валюте счёта)"), { target: { value: "1200" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(goal.saved).toBe(before + 1200));
  });
});

describe("accounts of a transfer", () => {
  it("asks where from and where to, and never the same account twice", async () => {
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Добавить операцию" }));
    const d = within(dialog());
    fireEvent.change(d.getByLabelText("Тип"), { target: { value: "transfer_own" } });
    const from = d.getByLabelText("Со счёта (откуда)") as HTMLSelectElement;
    const to = d.getByLabelText("На счёт (куда)") as HTMLSelectElement;
    expect(d.queryByLabelText("Описание")).toBeNull();
    const [a, b] = [from.value, to.value];
    expect(a).not.toBe(b);
    fireEvent.change(from, { target: { value: b } });
    expect([from.value, to.value]).toEqual([b, a]);
    fireEvent.change(d.getByLabelText("Сумма (в валюте счёта)"), { target: { value: "777" } });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.transactions.find((x) => x.amount === -777)).toMatchObject({
        accountId: b,
        counterAccountId: a,
      }),
    );
  });
});

describe("register of categories", () => {
  it("adds an own category, renames and hides it, and offers new ones inside an operation", async () => {
    await open("Операции");
    const panel = within(
      (await screen.findByRole("heading", { name: "Категории" })).closest("section")!,
    );
    fireEvent.change(panel.getByLabelText("Название новой категории"), {
      target: { value: "Питомец" },
    });
    fireEvent.click(panel.getByRole("button", { name: "Добавить категорию" }));
    fireEvent.click(await panel.findByRole("button", { name: "Переименовать: Питомец" }));
    const field = panel.getByLabelText("Новое название для «Питомец»");
    fireEvent.change(field, { target: { value: "Кот" } });
    fireEvent.click(panel.getByRole("button", { name: "Сохранить" }));
    fireEvent.click(await panel.findByRole("button", { name: "В архив: Кот" }));
    expect(await panel.findByRole("button", { name: "Вернуть из архива: Кот" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Добавить операцию" }));
    const d = within(dialog());
    const select = d.getByLabelText("Категория") as HTMLSelectElement;
    expect([...select.options].map((o) => o.text)).not.toContain("Кот");
    fireEvent.change(select, { target: { value: "__new" } });
    fireEvent.change(d.getByLabelText("Название новой категории"), {
      target: { value: "Подарки" },
    });
    fireEvent.click(d.getByRole("button", { name: "Создать" }));
    await waitFor(() => expect(select.selectedOptions[0]?.text).toBe("Подарки"));
  });
});

describe("payment cards: icons and decisions", () => {
  const rowOf = async (name: string) =>
    (await screen.findAllByText(name)).map((e) => e.closest(".nav-live-row")).find(Boolean) as HTMLElement;

  it("a payment the user entered is confirmed at once: no pill, no reject, delete stays", async () => {
    db.obligations.push({ id: "own", name: "Моя рассрочка", kind: "installment", amount: 20_000, dayOfMonth: 7, confirmed: true });
    await openPayments();
    const row = within(await rowOf("Моя рассрочка"));
    expect(row.queryByText("Подтверждено")).toBeNull();
    expect(row.queryByRole("button", { name: /Не мой платёж|Отклонить|Это мой платёж/ })).toBeNull();
    expect(row.getByRole("button", { name: "Удалить" })).toBeInTheDocument();
    expect(row.getByRole("button", { name: "Изменить" })).toBeInTheDocument();
  });

  it("a payment found in a statement can be confirmed or called not mine, and says what it does meanwhile", async () => {
    await openPayments();
    const row = within(await rowOf("Yandex Plus"));
    expect(row.getByText(/Найден по выписке/)).toBeInTheDocument();
    expect(row.getByRole("button", { name: "Это мой платёж" })).toBeInTheDocument();
    expect(row.getByRole("button", { name: "Не мой платёж" })).toBeInTheDocument();
  });

  it("the actions are icons with a name and a hint (aria-describedby; shown on hover, focus and long press)", async () => {
    db.obligations.push({ id: "own2", name: "Моя аренда", kind: "rent", amount: 90_000, dayOfMonth: 7, confirmed: true });
    await openPayments();
    const row = within(await rowOf("Моя аренда"));
    for (const name of ["Отметить оплаченным", "Привязка", "Изменить сумму", "Изменить", "Удалить"]) {
      const b = row.getByRole("button", { name });
      expect(b.textContent).toBe("");
      expect(b).toHaveAccessibleDescription(/.{10,}/);
    }
    expect(row.getAllByRole("tooltip", { hidden: true }).length).toBeGreaterThanOrEqual(5);
  });
});
