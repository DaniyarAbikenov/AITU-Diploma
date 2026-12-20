import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "@/shared/api/client";
import type { IncomeSource } from "@/shared/api/types";
import { PickReceipt } from "@/features/income/IncomeReceipts";

const op = (id: string, date: string) => ({
  transactionId: id,
  date,
  amount: 400_000,
  currency: "KZT" as const,
  merchant: `Поступление ${id}`,
  linked: false,
  linkedTo: null,
});

describe("picking the operation of a payout", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("asks first when the operation is far from the payout date", async () => {
    vi.spyOn(api, "receiptCandidates").mockResolvedValue({
      total: 2,
      items: [op("near", "2026-12-18"), op("far", "2026-12-03")],
    } as never);
    const pick = vi.spyOn(api, "pickReceipt").mockResolvedValue({} as IncomeSource);
    const ask = vi.fn(() => false);
    vi.stubGlobal("confirm", ask);
    render(
      <QueryClientProvider client={new QueryClient()}>
        <PickReceipt incomeId="1" period="2026-12-19" onPicked={() => undefined} />
      </QueryClientProvider>,
    );
    const buttons = await screen.findAllByRole("button", { name: "Это эта выплата" });
    fireEvent.click(buttons[1]);
    await waitFor(() => expect(ask).toHaveBeenCalledTimes(1));
    expect(pick).not.toHaveBeenCalled();
    fireEvent.click(buttons[0]);
    await waitFor(() => expect(pick).toHaveBeenCalledWith("1", "near", "2026-12-19"));
    expect(ask).toHaveBeenCalledTimes(1);
  });
});
