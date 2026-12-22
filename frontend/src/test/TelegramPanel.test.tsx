// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TelegramPanel } from "@/features/profile";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";

const show = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <TelegramPanel />
    </QueryClientProvider>,
  );

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("TelegramPanel", () => {
  it("shows nothing while the server has no bot", async () => {
    vi.spyOn(api, "telegram").mockResolvedValue({
      configured: false,
      linked: false,
      linkedAt: null,
    });
    const { container } = show();
    await vi.waitFor(() => expect(api.telegram).toHaveBeenCalled());
    expect(container.textContent).toBe("");
  });

  it("opens the bot with the one-time link and keeps the link if the pop-up is blocked", async () => {
    vi.spyOn(api, "telegram").mockResolvedValue({
      configured: true,
      linked: false,
      linkedAt: null,
    });
    vi.spyOn(api, "linkTelegram").mockResolvedValue({
      url: "https://t.me/test_bot?start=abc",
      expiresAt: new Date(Date.now() + 6e5).toISOString(),
    });
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    show();
    fireEvent.click(await screen.findByText(ru.prof.telegramLink));
    await vi.waitFor(() =>
      expect(open).toHaveBeenCalledWith("https://t.me/test_bot?start=abc", "_blank", "noopener"),
    );
    const again = await screen.findByText(ru.prof.telegramOpen);
    expect(again.getAttribute("href")).toBe("https://t.me/test_bot?start=abc");
    expect(screen.getByText(ru.prof.telegramWaiting)).toBeTruthy();
  });

  it("shows a connected chat and lets the person unlink it", async () => {
    vi.spyOn(api, "telegram").mockResolvedValue({
      configured: true,
      linked: true,
      linkedAt: "2026-12-22T10:00:00Z",
    });
    show();
    expect(await screen.findByText(ru.prof.telegramUnlink)).toBeTruthy();
    expect(screen.queryByText(ru.prof.telegramLink)).toBeNull();
  });

  it("switches what the bot sends on its own", async () => {
    vi.spyOn(api, "telegram").mockResolvedValue({
      configured: true,
      linked: true,
      linkedAt: "2026-12-22T10:00:00Z",
      digestOn: true,
      alertsOn: true,
      weeklyOn: true,
    });
    const set = vi.spyOn(api, "setTelegramTopics").mockResolvedValue({
      configured: true,
      linked: true,
      linkedAt: "2026-12-22T10:00:00Z",
      digestOn: false,
      alertsOn: true,
      weeklyOn: true,
    });
    show();
    fireEvent.click(await screen.findByLabelText(ru.prof.telegramDigest));
    await vi.waitFor(() => expect(set).toHaveBeenCalledWith({ digestOn: false }));
    await vi.waitFor(() =>
      expect((screen.getByLabelText(ru.prof.telegramDigest) as HTMLInputElement).checked).toBe(
        false,
      ),
    );
  });
});
