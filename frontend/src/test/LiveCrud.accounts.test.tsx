import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { api } from "@/shared/api/client";
import { accounts, db } from "@/shared/api/mock";
import { clickAdd, dialog, open, resetLiveCrudBeforeEach } from "@/test/live-crud";
import { choose } from "@/test/choose";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

resetLiveCrudBeforeEach();

describe("foreign-currency accounts", () => {
  it("adds a USD account and shows its tenge equivalent with the NBK rate date", async () => {
    await open("Профиль");
    fireEvent.click(await screen.findByRole("button", { name: /Добавить вручную/ }));
    fireEvent.change(screen.getByLabelText("Банк или место хранения"), {
      target: { value: "Freedom Bank" },
    });
    fireEvent.change(screen.getByLabelText("Название счёта"), { target: { value: "Долларовый" } });
    const form = screen.getByLabelText("Название счёта").closest("form")!;
    choose(within(form).getByLabelText("Валюта счёта"), "USD");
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
  it("converts in the rate widget in the corner (it replaced «Цены и курс»)", async () => {
    // a wide window: from 1100 px the rates are in the top bar (narrower, they are in the account menu)
    const was = window.matchMedia;
    window.matchMedia = ((query: string) => ({
      ...was(query),
      matches: query.includes("min-width: 1100px"),
    })) as typeof window.matchMedia;
    await open("План");
    fireEvent.click(await screen.findByRole("button", { name: "Калькулятор валют" }));
    expect(await screen.findByText(/Результат: 45 259 ₸/)).toBeInTheDocument();
    // the user picks the currencies shown in the corner
    fireEvent.click(screen.getByRole("checkbox", { name: /1 EUR/ }));
    expect(
      screen.getByRole("button", { name: "Калькулятор валют", hidden: true }),
    ).toHaveTextContent(/EUR/);
    window.matchMedia = was;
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
      expect(
        await screen.findByText(`Операций без счёта: ${n}`, { exact: false }),
      ).toBeInTheDocument();
      expect(name).toBeTruthy();
    } finally {
      restore(before);
    }
  });
  it("moves the operations to another account", async () => {
    const before = snapshot();
    try {
      const [from, to] = [
        accounts[0],
        accounts.find((a) => a.id !== accounts[0].id && a.currency === accounts[0].currency)!,
      ];
      const n = db.transactions.filter((t) => t.accountId === from.id).length;
      const had = db.transactions.filter((t) => t.accountId === to.id).length;
      const { d } = await removeFirst();
      fireEvent.click(d.getByLabelText("Перенести на другой счёт"));
      choose(d.getByLabelText("Перенести на счёт"), to.id);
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
    await clickAdd("Добавить операцию");
    const d = within(dialog());
    choose(d.getByLabelText("Тип"), "transfer_own");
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
    await clickAdd(/Импорт выписки/);
    const input = screen.getByLabelText("Выбрать файлы") as HTMLInputElement;
    fireEvent.change(input, {
      target: { files: [new File(["%PDF"], "kaspi.pdf", { type: "application/pdf" })] },
    });
    expect(await screen.findByText("Проверьте перед загрузкой")).toBeInTheDocument();
    expect(screen.getByText(/подобран по названию/)).toBeInTheDocument();
    expect(spy).not.toHaveBeenCalled(); // nothing is written by the preview
    choose(screen.getByLabelText("Это счёт"), "new");
    fireEvent.click(screen.getByRole("button", { name: "Загрузить в выбранный счёт" }));
    // no bank is sent: the server detects it from the file
    await waitFor(() => expect(spy).toHaveBeenCalledWith("", expect.any(File), "new"));
  });

  it("reads several files, each with its own account, and imports them with one confirmation", async () => {
    const preview = vi.spyOn(api, "previewStatement");
    const spy = vi.spyOn(api, "importStatement");
    await open("Операции");
    await clickAdd(/Импорт выписки/);
    const files = ["card.pdf", "deposit.pdf"].map(
      (n) => new File(["%PDF"], n, { type: "application/pdf" }),
    );
    fireEvent.change(screen.getByLabelText("Выбрать файлы"), { target: { files } });
    expect(await screen.findByRole("button", { name: "Загрузить все (2)" })).toBeInTheDocument();
    expect(preview).toHaveBeenCalledTimes(2);
    expect(screen.getAllByLabelText("Это счёт")).toHaveLength(2);
    choose(screen.getAllByLabelText("Это счёт")[1], "new");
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
