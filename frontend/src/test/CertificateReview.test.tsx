import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "@/shared/api/client";
import { choose } from "@/test/choose";
import { CertificateReview } from "@/features/import-statement";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("shows the difference with the loan and saves only what was confirmed", async () => {
  const apply = vi
    .spyOn(api, "applyCertificate")
    .mockResolvedValue({ updated: 1, created: 0, closed: 0 });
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
              dayOfMonth: 15,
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
  expect(apply).toHaveBeenCalledWith(
    "2026-10-18",
    [{ key: "a", action: "update", loanId: "7", debt: 214000, overdue: 0, closedOn: null }],
    [],
  );
});

it("asks about a loan the certificate no longer lists and closes it only on the person's word", async () => {
  const apply = vi
    .spyOn(api, "applyCertificate")
    .mockResolvedValue({ updated: 0, created: 0, closed: 1 });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CertificateReview
        onSaved={vi.fn()}
        certificate={{
          issuedOn: "2026-12-20",
          loans: [],
          contracts: [],
          missing: [{ id: "9", name: "Пылесос", payment: 9000, dayOfMonth: 12, debtLeft: 18000 }],
        }}
      />
    </QueryClientProvider>,
  );
  expect(screen.getByText(/Один кредит пропал из справки/)).toBeTruthy();
  const save = screen.getByRole("button", { name: "Сохранить остатки" }) as HTMLButtonElement;
  expect(save.disabled).toBe(true); // nothing said yet: nothing to save
  fireEvent.click(screen.getByRole("button", { name: "Закрыт" }));
  expect(save.disabled).toBe(false);
  fireEvent.click(save);
  await waitFor(() => expect(apply).toHaveBeenCalledWith("2026-12-20", [], ["9"]));
});

it("counts the payment of a new loan from the term and takes the day of the known loans", async () => {
  const apply = vi
    .spyOn(api, "applyCertificate")
    .mockResolvedValue({ updated: 0, created: 1, closed: 0 });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CertificateReview
        onSaved={() => {}}
        certificate={{
          issuedOn: "2026-10-18",
          loans: [{ id: "7", name: "Телефон", payment: 25000, dayOfMonth: 15, debtLeft: 240000 }],
          contracts: [
            {
              key: "a",
              title: "Кредит на Покупки от 14.03.2026",
              limit: 300000,
              debt: 200000,
              overdue: 0,
              closed: false,
            },
          ],
        }}
      />
    </QueryClientProvider>,
  );
  choose(screen.getByRole("combobox"), "new");
  expect(screen.getByLabelText(/День платежа/)).toHaveValue("15");
  const save = screen.getByRole("button", { name: "Сохранить остатки" });
  expect(save).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "12" }));
  expect(screen.getByText(/Платёж 25.000.*примерно 8/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Другой" }));
  expect(save).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Своё число месяцев"), { target: { value: "10" } });
  fireEvent.click(save);
  await waitFor(() => expect(apply).toHaveBeenCalled());
  expect(apply.mock.calls[0][1][0]).toMatchObject({
    action: "create",
    kind: "installment",
    payment: 30000,
    dayOfMonth: 15,
  });
});
