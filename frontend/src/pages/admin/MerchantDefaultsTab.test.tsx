import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { adminApi, type MerchantDefault } from "@/shared/api/admin";
import { MerchantDefaultsTab } from "./MerchantDefaultsTab";

const row: MerchantDefault = {
  key: "coffee lab",
  defaultId: "food",
  defaultName: "Продукты",
  defaultFrom: "catalog",
  decision: null,
  people: 11,
  disagree: 5,
  disagreeShare: 0.45,
  choices: [
    { categoryId: "food", name: "Продукты", people: 6 },
    { categoryId: "cafe", name: "Кафе и доставка", people: 5 },
  ],
  decidedAt: null,
};
const show = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MerchantDefaultsTab />
    </QueryClientProvider>,
  );
beforeEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("MerchantDefaultsTab", () => {
  it("shows the counters of a disputed merchant", async () => {
    vi.spyOn(adminApi, "merchantDefaults").mockResolvedValue([row]);
    show();
    expect(await screen.findByText("coffee lab")).toBeTruthy();
    expect(screen.getByText(/Выбрали 11, не согласны 5/)).toBeTruthy();
    expect(screen.getByText(/45 % не согласны/)).toBeTruthy();
  });

  it("sets the chosen category and can keep the default", async () => {
    vi.spyOn(adminApi, "merchantDefaults").mockResolvedValue([row]);
    const decide = vi
      .spyOn(adminApi, "decideMerchant")
      .mockResolvedValue({ ...row, decision: "keep" });
    show();
    await screen.findByText("coffee lab");
    fireEvent.click(screen.getByRole("button", { name: "Сделать по умолчанию" }));
    await waitFor(() => expect(decide).toHaveBeenCalledWith("coffee lab", "cafe"));
    fireEvent.click(screen.getByRole("button", { name: "Оставить как есть" }));
    await waitFor(() => expect(decide).toHaveBeenCalledWith("coffee lab", null));
  });

  it("says so when nothing is disputed", async () => {
    vi.spyOn(adminApi, "merchantDefaults").mockResolvedValue([]);
    show();
    expect(await screen.findByText("Спорных продавцов нет.")).toBeTruthy();
  });
});
