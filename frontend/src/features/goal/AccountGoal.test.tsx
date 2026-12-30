import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { accounts, db } from "@/shared/api/mock";
import type { Account } from "@/shared/api/types";
import { AccountGoal } from "./AccountGoal";
import type { LiveGoal } from "@/shared/model/types";

const box: Account = {
  id: "ag1",
  bank: "Halyk Bank",
  name: "Копилка",
  currency: "KZT",
  balance: 500_000,
  kind: "savings",
  confirmed: true,
};
const goal = (id: string, name: string, accountId: string | null = null) =>
  ({
    id,
    name,
    accountId,
    target: 1_000_000,
    saved: 0,
    monthly: 0,
    deadline: "2027-06",
  }) as LiveGoal;
let kept: typeof db.goals;

function show(account: Account, linked: LiveGoal | null, goals: LiveGoal[]) {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <AccountGoal
        account={account}
        goal={linked}
        goals={goals}
        today="2026-10-20"
        notify={() => {}}
      />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  kept = db.goals;
  db.goals = [goal("a", "Квартира"), goal("b", "Отпуск", "other")];
  accounts.push(box);
});
afterEach(() => {
  cleanup();
  db.goals = kept;
  accounts.splice(
    accounts.findIndex((a) => a.id === box.id),
    1,
  );
});

describe("the goal of an account", () => {
  it("links a free goal; a goal of another account is not offered", async () => {
    show(box, null, db.goals as LiveGoal[]);
    expect(screen.getByText("Цель: нет")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Выбрать" }));
    const sheet = within(await screen.findByRole("dialog", { name: "Цель этого счёта" }));
    expect(sheet.queryByRole("button", { name: "Отпуск" })).toBeNull();
    expect(sheet.queryByText(/перестанут входить/)).toBeNull();
    fireEvent.click(sheet.getByRole("button", { name: "Квартира" }));
    await waitFor(() => expect(db.goals.find((g) => g.id === "a")?.accountId).toBe(box.id));
  });

  it("«Без цели» unlinks; a deposit says what linking does", async () => {
    db.goals = [goal("a", "Квартира", box.id)];
    show({ ...box, kind: "deposit" }, db.goals[0] as LiveGoal, db.goals as LiveGoal[]);
    fireEvent.click(screen.getByRole("button", { name: "Сменить" }));
    const sheet = within(await screen.findByRole("dialog"));
    expect(
      sheet.getByText("Деньги с депозита перестанут входить в «можно тратить»"),
    ).toBeInTheDocument();
    expect(sheet.queryByRole("button", { name: "Создать цель для этого счёта" })).toBeNull();
    fireEvent.click(sheet.getByRole("button", { name: "Без цели" }));
    await waitFor(() => expect(db.goals[0].accountId).toBeNull());
  });

  it("offers a new goal already set to this account", async () => {
    db.goals = [];
    show(box, null, []);
    fireEvent.click(screen.getByRole("button", { name: "Выбрать" }));
    fireEvent.click(await screen.findByRole("button", { name: "Создать цель для этого счёта" }));
    const sheet = within(await screen.findByRole("dialog"));
    // the account is already chosen, so the saved amount is not asked: it is the balance of the account
    expect(await sheet.findByText("Halyk Bank · Копилка")).toBeInTheDocument();
    expect(sheet.queryByLabelText("Уже накоплено")).toBeNull();
  });
});
