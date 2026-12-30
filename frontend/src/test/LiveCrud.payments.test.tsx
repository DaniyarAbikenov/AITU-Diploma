import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { accounts, db } from "@/shared/api/mock";
import { todayIn } from "@/shared/lib/safe-to-spend";
import { dialog, open, openPayments, resetLiveCrudBeforeEach } from "@/test/live-crud";
import { showMonth } from "@/shared/lib/date-input";
import { choose, optionTexts } from "@/test/choose";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

resetLiveCrudBeforeEach();

describe("obligations and planned items", () => {
  it("shows the rate only for a credit, the debt only for a credit or installment, and sums utility parts", async () => {
    await openPayments();
    fireEvent.click((await screen.findAllByRole("button", { name: "Добавить платёж" }))[0]);
    const d = within(dialog());
    const kind = d.getByLabelText("Тип");
    expect(optionTexts(kind)).toContain("Налоги");
    const rate = () => d.queryByLabelText("Ставка по долгу, % в год (если известна)");
    const debt = () => d.queryByLabelText("Остаток долга, ₸ (если известен)");
    choose(kind, "rent");
    expect([rate(), debt()]).toEqual([null, null]);
    choose(kind, "installment");
    expect([rate(), debt() === null]).toEqual([null, false]);
    choose(kind, "credit");
    expect(rate()).not.toBeNull();
    expect(debt()).not.toBeNull();
    choose(kind, "utility");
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

  it("a debt to a person is paid by choice: no rate, no place in the queue, what is left is kept", async () => {
    await openPayments();
    fireEvent.click((await screen.findAllByRole("button", { name: "Добавить платёж" }))[0]);
    const d = within(dialog());
    const queue = "Очередь, если денег не хватит на все платежи";
    expect(d.queryByLabelText(queue)).not.toBeNull();
    choose(d.getByLabelText("Тип"), "private");
    expect(d.queryByLabelText(queue)).toBeNull();
    expect(dialog()).toHaveTextContent("Договорились о дате возврата?");
    fireEvent.change(d.getByLabelText("Название"), { target: { value: "Айгерим" } });
    fireEvent.change(d.getByLabelText("Сумма, ₸"), { target: { value: "10000" } });
    fireEvent.change(d.getByLabelText("День месяца"), { target: { value: "10" } });
    fireEvent.change(d.getByLabelText("Остаток долга, ₸ (если известен)"), {
      target: { value: "100000" },
    });
    fireEvent.click(d.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.name === "Айгерим")).toMatchObject({
        kind: "private",
        debtLeft: 100000,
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
    // no second entry point on the month: the list is the «Платежи и доходы» section of the plan
    expect(screen.queryByRole("region", { name: "Обязательные расходы" })).toBeNull();
    const views = await screen.findAllByRole("button", { name: "Платежи и доходы" });
    fireEvent.click(views[0]);
    expect(screen.getAllByRole("button", { name: "Изменить сумму" }).length).toBeGreaterThan(0);
    fireEvent.click(screen.getAllByRole("button", { name: "Добавить платёж" })[0]);
    // the field shows the month day-first, «12.2026»
    expect(within(dialog()).getByLabelText("Первый месяц платежа")).toHaveValue(
      showMonth(todayIn().slice(0, 7)),
    );
  });
  it("keeps no list of payments and no link to them in Профиль", async () => {
    await open("Профиль");
    expect(await screen.findByText("Ваши счета")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Платежи и доходы" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Добавить платёж" })).toBeNull();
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
    fireEvent.click(r.getByRole("button", { name: "Сделать правилом" }));
    expect(r.getByLabelText("Если в описании есть")).toHaveValue(
      "Услуги Қазақтелеком по лицевому счету",
    );
    // second way: a mask
    const input = await r.findByLabelText("Если в описании есть");
    fireEvent.change(input, { target: { value: "аб" } });
    expect(r.getByText("Введите минимум 3 буквы или цифры.")).toBeInTheDocument();
    expect(r.getByRole("button", { name: "Добавить правило" })).toBeDisabled();
    fireEvent.change(input, { target: { value: "ҚАЗАҚТЕЛЕКОМ*счету" } });
    expect(await r.findByText("Подходит операций: 1.")).toBeInTheDocument();
    fireEvent.click(r.getByRole("button", { name: "Добавить правило" }));
    fireEvent.click(await r.findByRole("button", { name: "Не тот платёж" }, slow));
    fireEvent.click(await r.findByRole("button", { name: "Вернуть" }, slow));
    await r.findByRole("button", { name: "Не тот платёж" }, slow);
    fireEvent.click(r.getByRole("button", { name: "Изменить правило" }));
    fireEvent.change(r.getByLabelText("Правило"), { target: { value: "лицевому" } });
    fireEvent.click(r.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(db.obligations.find((o) => o.id === "net")?.matchRules).toMatchObject([
        { pattern: "лицевому" },
      ]),
    );
    fireEvent.click(await r.findByRole("button", { name: "Удалить правило" }, slow));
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
    fireEvent.click(within(row).getByRole("button", { name: "Операции дохода" }));
    const r = within(dialog());
    fireEvent.change(r.getByLabelText("Поиск по операциям"), { target: { value: "ромашка" } });
    expect(await r.findByText("Подходит операций: 1.", {}, slow)).toBeInTheDocument();
    fireEvent.click(r.getByRole("button", { name: "Это этот доход" }));
    await waitFor(() =>
      expect(db.income.find((i) => i.id === "i2")?.receipts?.[0]?.transactionId).toBe("pay1"),
    );
    expect(await r.findByText(/пришёл .*250\s000 ₸ · ТОО Ромашка/, {}, slow)).toBeInTheDocument();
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
      kind: "deposit",
      confirmed: true,
    });
    accounts.push({
      id: "sav2",
      bank: "Halyk Bank",
      name: "Накопительный",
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
    // «Заморозка» is offered on every account, a «накопительный» one included
    expect(screen.getAllByRole("button", { name: "Заморозка" }).length).toBeGreaterThanOrEqual(
      accounts.length,
    );
    // a «накопительный» account has no choice: it says what happens
    expect(screen.getByText("Пополнения этого счёта считаются тратой")).toBeInTheDocument();
    expect(
      screen.queryByLabelText("Пополнения этого счёта считать тратой: Накопительный"),
    ).toBeNull();
    fireEvent.change(screen.getByLabelText("Если в описании есть"), {
      target: { value: "отбасы*депозит" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Добавить правило" }));
    expect(await screen.findByText("отбасы*депозит", {}, slow)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Удалить правило" }));
    await waitFor(() => expect(screen.queryByText("отбасы*депозит")).not.toBeInTheDocument(), slow);
    for (const id of ["sav1", "sav2"])
      accounts.splice(
        accounts.findIndex((a) => a.id === id),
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
      (await screen.findAllByRole("button", { name: "Добавить разовый платёж или доход" }))[0],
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
