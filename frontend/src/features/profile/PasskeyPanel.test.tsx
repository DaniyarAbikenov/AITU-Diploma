import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { PasskeyPanel } from "./PasskeyPanel";
import { api } from "@/shared/api/client";

const show = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <PasskeyPanel />
    </QueryClientProvider>,
  );

describe("PasskeyPanel", () => {
  it("shows nothing while the server has passkeys off", async () => {
    vi.spyOn(api, "passkeys").mockResolvedValue({ enabled: false, items: [] });
    const { container } = show();
    await new Promise((r) => setTimeout(r, 20));
    expect(container).toBeEmptyDOMElement();
  });
  it("lists the keys of the person", async () => {
    vi.spyOn(api, "passkeys").mockResolvedValue({
      enabled: true,
      items: [{ id: 1, name: "iPhone", createdAt: "2026-12-01T10:00:00Z", lastUsedAt: null }],
    });
    show();
    expect(await screen.findByText(/iPhone/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Удалить/ })).toBeInTheDocument();
  });
  it("is hidden inside the Telegram Mini App", async () => {
    sessionStorage.setItem("tg_miniapp", "1");
    vi.spyOn(api, "passkeys").mockResolvedValue({ enabled: true, items: [] });
    const { container } = show();
    await new Promise((r) => setTimeout(r, 20));
    sessionStorage.removeItem("tg_miniapp");
    expect(container).toBeEmptyDOMElement();
  });
});
