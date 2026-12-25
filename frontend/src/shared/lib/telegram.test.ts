import { afterEach, describe, expect, it, vi } from "vitest";
import { installBearer, isMiniApp, prepareWebApp, type TelegramWebApp } from "./telegram";

const app = (extra: Partial<TelegramWebApp> = {}): TelegramWebApp => ({
  initData: "query_id=1",
  themeParams: { bg_color: "#17212b" },
  colorScheme: "dark",
  ready: vi.fn(),
  expand: vi.fn(),
  close: vi.fn(),
  openLink: vi.fn(),
  ...extra,
});

afterEach(() => {
  delete (window as { Telegram?: unknown }).Telegram;
  sessionStorage.clear();
  document.documentElement.removeAttribute("data-tg");
});

describe("Telegram Mini App helpers", () => {
  it("is a Mini App only when Telegram gave signed data or the tab was opened that way", () => {
    expect(isMiniApp()).toBe(false);
    window.Telegram = { WebApp: app() };
    expect(isMiniApp()).toBe(true);
    window.Telegram = { WebApp: app({ initData: "" }) };
    expect(isMiniApp()).toBe(false);
    sessionStorage.setItem("tg_miniapp", "1");
    expect(isMiniApp()).toBe(true);
  });

  it("opens the app to full height, takes the theme and remembers the tab", () => {
    const a = app({
      disableVerticalSwipes: vi.fn(),
      setBackgroundColor: vi.fn(),
      setHeaderColor: vi.fn(),
    });
    prepareWebApp(a);
    expect(a.ready).toHaveBeenCalled();
    expect(a.expand).toHaveBeenCalled();
    expect(a.setBackgroundColor).toHaveBeenCalledWith("#17212b");
    expect(document.documentElement.dataset.tg).toBe("dark");
    expect(sessionStorage.getItem("tg_miniapp")).toBe("1");
  });

  it("adds the Bearer token to requests to our API and to nothing else", async () => {
    const seen: Array<{ url: string; auth: string | null }> = [];
    window.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      seen.push({ url: String(input), auth: new Headers(init?.headers).get("Authorization") });
      return new Response("{}");
    }) as typeof fetch;
    installBearer("tok123");
    await fetch("/api/v1/auth/session");
    await fetch("https://example.com/x");
    await fetch("/api/v1/me", { headers: { Authorization: "Bearer other" } });
    expect(seen[0].auth).toBe("Bearer tok123");
    expect(seen[1].auth).toBeNull();
    expect(seen[2].auth).toBe("Bearer other");
  });
});
