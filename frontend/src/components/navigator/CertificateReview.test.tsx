import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import { CertificateReview } from "./live/CertificateReview";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("shows the difference with the loan and saves only what was confirmed", async () => {
  const apply = vi.spyOn(api, "applyCertificate").mockResolvedValue({ updated: 1, created: 0 });
  const saved = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CertificateReview
        onSaved={saved}
        certificate={{
          issuedOn: "2026-10-18",
          loans: [
            {
              id: "7",
              name: "Телефон",
              payment: 25000,
              debtLeft: 240000,
              debtTypedOn: "2026-09-01",
            },
          ],
          contracts: [
            {
              key: "a",
              title: "Кредит на Покупки от 14.03.2026",
              debt: 214000,
              overdue: 0,
              closed: false,
              loanId: "7",
            },
            {
              key: "b",
              title: "Карта для платежей от 02.06.2025",
              debt: 48000,
              overdue: 1200,
              closed: false,
            },
          ],
        }}
      />
    </QueryClientProvider>,
  );
  expect(screen.getByText(/В приложении 240.000.*меньше/)).toBeTruthy();
  expect(apply).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Сохранить остатки" }));
  await waitFor(() => expect(saved).toHaveBeenCalled());
  expect(apply).toHaveBeenCalledWith("2026-10-18", [
    { key: "a", action: "update", loanId: "7", debt: 214000, overdue: 0, closedOn: null },
  ]);
});
