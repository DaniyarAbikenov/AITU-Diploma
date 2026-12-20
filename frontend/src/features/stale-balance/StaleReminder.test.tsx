import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import type { Account } from "@/shared/api/types";
import { StaleReminder } from "./StaleReminder";

const acc = (balanceAsOf: string | null): Account =>
  ({
    id: "a1",
    bank: "Kaspi",
    name: "Gold",
    currency: "KZT",
    balance: 1000,
    kind: "current",
    confirmed: true,
    balanceKnown: balanceAsOf !== null,
    balanceAsOf,
  }) as Account;

const show = (accounts: Account[]) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <StaleReminder accounts={accounts} today="2026-12-06" userId="u1" notify={() => undefined} />
    </QueryClientProvider>,
  );

describe("StaleReminder", () => {
  beforeEach(() => localStorage.clear());

  it("asks for the balance when it is older than three days, with the date", () => {
    show([acc("2026-12-01")]);
    expect(screen.getByRole("heading", { name: "Остаток устарел" })).toBeInTheDocument();
    expect(screen.getByText(/известен на 1 декабря: это 5 дн\. назад/)).toBeInTheDocument();
  });

  it("stays quiet when the balance is recent", () => {
    const { container } = show([acc("2026-12-04")]);
    expect(container).toBeEmptyDOMElement();
  });

  it("goes away until tomorrow after «Напомнить завтра»", () => {
    const { container, unmount } = show([acc("2026-12-01")]);
    fireEvent.click(screen.getByRole("button", { name: "Напомнить завтра" }));
    expect(container).toBeEmptyDOMElement();
    unmount();
    expect(show([acc("2026-12-01")]).container).toBeEmptyDOMElement();
  });
});
