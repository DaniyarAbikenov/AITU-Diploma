import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { api } from "@/api/client";
import { db } from "@/api/mock";
import { dialog, open, openPayments, resetLiveCrudBeforeEach } from "@/test/live-crud";
vi.mock("@/components/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

resetLiveCrudBeforeEach();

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

describe("register of categories", () => {
  it("adds an own category, renames and hides it, and offers new ones inside an operation", async () => {
    await open("Операции");
    // the register is the third tab of the categories window
    fireEvent.click(await screen.findByRole("button", { name: /^Категории/ }));
    const cats = await screen.findByRole("dialog", { name: "Категории и правила" });
    fireEvent.click(within(cats).getByRole("tab", { name: "Категории" }));
    const panel = within(within(cats).getByRole("tabpanel"));
    fireEvent.change(panel.getByLabelText("Название новой категории"), {
      target: { value: "Питомец" },
    });
    fireEvent.click(panel.getByRole("button", { name: "Добавить категорию" }));
    fireEvent.click(await panel.findByRole("button", { name: "Переименовать: Питомец" }));
    const field = panel.getByLabelText("Новое название для «Питомец»");
    fireEvent.change(field, { target: { value: "Кот" } });
    fireEvent.click(panel.getByRole("button", { name: "Сохранить" }));
    fireEvent.click(await panel.findByRole("button", { name: "В архив: Кот" }));
    expect(
      await panel.findByRole("button", { name: "Вернуть из архива: Кот" }),
    ).toBeInTheDocument();
    fireEvent.click(within(cats).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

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
    (await screen.findAllByText(name))
      .map((e) => e.closest(".nav-live-row"))
      .find(Boolean) as HTMLElement;

  it("a payment the user entered is confirmed at once: no pill, no reject, delete stays", async () => {
    db.obligations.push({
      id: "own",
      name: "Моя рассрочка",
      kind: "installment",
      amount: 20_000,
      dayOfMonth: 7,
      confirmed: true,
    });
    await openPayments();
    const row = within(await rowOf("Моя рассрочка"));
    expect(row.queryByText("Подтверждено")).toBeNull();
    expect(
      row.queryByRole("button", { name: /Не мой платёж|Отклонить|Это мой платёж/ }),
    ).toBeNull();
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
    db.obligations.push({
      id: "own2",
      name: "Моя аренда",
      kind: "rent",
      amount: 90_000,
      dayOfMonth: 7,
      confirmed: true,
    });
    await openPayments();
    const row = within(await rowOf("Моя аренда"));
    for (const name of [
      "Отметить оплаченным",
      "Привязка",
      "Изменить сумму",
      "Изменить",
      "Удалить",
    ]) {
      const b = row.getByRole("button", { name });
      expect(b.textContent).toBe("");
      expect(b).toHaveAccessibleDescription(/.{10,}/);
    }
    expect(row.getAllByRole("tooltip", { hidden: true }).length).toBeGreaterThanOrEqual(5);
  });
});
