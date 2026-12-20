import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { api } from "@/shared/api/client";
import type { ImportReport } from "@/shared/api/types";
import { accounts, db } from "@/shared/api/mock";
import { open, openPayments, resetLiveCrudBeforeEach } from "@/test/live-crud";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

resetLiveCrudBeforeEach();

/** The report of an Otbasy deposit statement (synthetic): a goal and the monthly top-up to decide. */
function otbasyReport(goal: Partial<NonNullable<ImportReport["goalProposal"]>> = {}): ImportReport {
  const deposit = accounts[0];
  return {
    id: "b1",
    status: "done",
    parsed: 8,
    needsReview: 0,
    period: { from: "2026-01-01", to: "2026-05-01" },
    bank: "Otbasy Bank",
    accountId: deposit.id,
    accountName: deposit.name,
    notes: [
      "Вознаграждение за текущий год начислено 211,00 ₸: банк зачислит его в конце года, в операции оно не входит",
    ],
    goalProposal: { accountId: deposit.id, accountName: deposit.name, name: "Квартира", ...goal },
    topupPayment: {
      id: "ob-topup",
      name: "Пополнение: Отбасы Депозит *ABCD",
      amount: 22000,
      dayOfMonth: 12,
      estimated: true,
    },
  };
}

async function importOtbasy(report: ImportReport) {
  vi.spyOn(api, "importStatement").mockResolvedValue(report);
  await open("Операции");
  fireEvent.click(await screen.findByRole("button", { name: /Импорт выписки/ }));
  fireEvent.change(screen.getByLabelText("Выбрать файлы"), {
    target: { files: [new File(["%PDF"], "otbasy.pdf", { type: "application/pdf" })] },
  });
  fireEvent.click(await screen.findByRole("button", { name: "Загрузить в выбранный счёт" }));
  return within(await screen.findByLabelText("Этот депозит нужно пополнять каждый месяц"));
}

describe("a deposit that needs a monthly top-up (Otbasy)", () => {
  it("proposes a goal «Квартира» on the deposit and the top-up as a payment with «уточните сумму»", async () => {
    const box = await importOtbasy(otbasyReport());
    expect(box.getByText(/пополнение 22 000 ₸ около 12 числа/)).toBeInTheDocument();
    expect(box.getByText(/сумма примерная, уточните её/)).toBeInTheDocument();
    expect(screen.getByText(/начислено 211,00 ₸/)).toBeInTheDocument();
    // nothing is created before the click: the form opens prefilled with the name and the deposit
    const before = db.goals.length;
    fireEvent.click(box.getByRole("button", { name: "Создать цель «Квартира» на этом депозите" }));
    expect(box.getByLabelText("Название цели")).toHaveValue("Квартира");
    expect(db.goals).toHaveLength(before);
    fireEvent.click(box.getByRole("button", { name: "Уточнить и подтвердить платёж" }));
    await waitFor(() => expect(window.location.search).toContain("tab=payments"));
  });

  it("offers to link an existing housing goal instead of a second one", async () => {
    const goal = db.goals[0];
    const spy = vi.spyOn(api, "updateGoal");
    const box = await importOtbasy(otbasyReport({ goalId: goal.id, goalName: goal.name }));
    fireEvent.click(
      box.getByRole("button", { name: `Связать цель «${goal.name}» с этим депозитом` }),
    );
    await waitFor(() => expect(spy).toHaveBeenCalledWith(goal.id, { accountId: accounts[0].id }));
    expect(await box.findByText("Цель связана с депозитом")).toBeInTheDocument();
  });

  it("marks the proposed top-up in the payments as an estimate until it is confirmed", async () => {
    db.obligations.push({
      id: "ob-topup",
      name: "Пополнение: Отбасы Депозит *ABCD",
      kind: "savings",
      amount: 22000,
      dayOfMonth: 12,
      confirmed: false,
      detected: true,
      amountEstimated: true,
      accountId: accounts[0].id,
    });
    await openPayments();
    const row = (await screen.findAllByText("Пополнение: Отбасы Депозит *ABCD"))
      .map((e) => e.closest(".nav-live-row"))
      .find(Boolean) as HTMLElement;
    expect(within(row).getByText(/Пополнение накоплений/)).toBeInTheDocument();
    expect(within(row).getByText(/Сумма примерная/)).toBeInTheDocument();
  });
});
