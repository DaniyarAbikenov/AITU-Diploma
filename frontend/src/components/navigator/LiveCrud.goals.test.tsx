import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { api } from "@/api/client";
import { accounts, db } from "@/api/mock";
import { dialog, open, resetLiveCrudBeforeEach } from "@/test/live-crud";
vi.mock("@/components/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

resetLiveCrudBeforeEach();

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

describe("savings account for goals", () => {
  it("is offered first in the invest dialog", async () => {
    const kind = accounts[0].kind;
    Object.assign(accounts[0], { kind: "savings" });
    try {
      await open("Цели");
      fireEvent.click((await screen.findAllByRole("button", { name: "Вложить" }))[0]);
      const d = within(dialog());
      const to = d.getByLabelText("На счёт (куда)") as HTMLSelectElement;
      expect(to.value).toBe(accounts[0].id);
      expect(to.options[0].value).toBe(accounts[0].id);
      expect(to.options[0].textContent).not.toContain("для цел");
      expect((d.getByLabelText("Со счёта (откуда)") as HTMLSelectElement).value).toBe(
        accounts[1].id,
      );
    } finally {
      Object.assign(accounts[0], { kind });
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
