import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { _setInstallForTest, installWay, isIosSafari, shouldNudge } from "@/shared/lib/pwa";
import { InstallButton, InstallNudge, useInstallNudgeAllowed } from "./InstallPrompt";

const IPHONE =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1";
const IPAD_AS_MAC =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15";
const CHROME_IOS =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0 Mobile/15E148 Safari/604.1";
const FIREFOX_DESKTOP = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0";
const DAY = 24 * 60 * 60 * 1000;

function storage() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    clear: () => values.clear(),
  };
}
const fakePrompt = (outcome: "accepted" | "dismissed" = "accepted") =>
  Object.assign(new Event("beforeinstallprompt"), {
    prompt: vi.fn(() => Promise.resolve()),
    userChoice: Promise.resolve({ outcome }),
  });

beforeEach(() => {
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
});
afterEach(() => {
  cleanup();
  _setInstallForTest(null);
  vi.unstubAllGlobals();
});

describe("how the app is installed", () => {
  it("knows Safari on iPhone and iPad, and not the other iOS browsers", () => {
    expect(isIosSafari(IPHONE, 5)).toBe(true);
    expect(isIosSafari(IPAD_AS_MAC, 5)).toBe(true);
    expect(isIosSafari(IPAD_AS_MAC, 0)).toBe(false); // a real Mac
    expect(isIosSafari(CHROME_IOS, 5)).toBe(false);
    expect(isIosSafari(FIREFOX_DESKTOP, 0)).toBe(false);
  });
  it("offers nothing in an installed window or in a browser that cannot install", () => {
    expect(installWay({ ua: IPHONE, touchPoints: 5, standalone: true }, false)).toBeNull();
    expect(installWay({ ua: FIREFOX_DESKTOP, touchPoints: 0, standalone: false }, true)).toBe(
      "prompt",
    );
    expect(
      installWay({ ua: FIREFOX_DESKTOP, touchPoints: 0, standalone: false }, false),
    ).toBeNull();
    expect(installWay({ ua: IPHONE, touchPoints: 5, standalone: false }, false)).toBe("ios");
  });
  it("the notice by itself: from the second visit, not for 30 days after «Не сейчас»", () => {
    const now = Date.parse("2026-12-08T12:00:00Z");
    expect(shouldNudge({ visits: 1, laterAt: null, now })).toBe(false);
    expect(shouldNudge({ visits: 2, laterAt: null, now })).toBe(true);
    expect(shouldNudge({ visits: 5, laterAt: now - 29 * DAY, now })).toBe(false);
    expect(shouldNudge({ visits: 5, laterAt: now - 30 * DAY, now })).toBe(true);
  });
});

describe("«Установить приложение»", () => {
  it("asks the browser's own question only on a press", async () => {
    const e = fakePrompt();
    render(<InstallButton />);
    expect(screen.queryByRole("button", { name: "Установить приложение" })).toBeNull();
    act(() => _setInstallForTest(e as never));
    expect(e.prompt).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Установить приложение" }));
    expect(e.prompt).toHaveBeenCalledTimes(1);
  });
  it("is gone once the app is installed", () => {
    render(<InstallButton />);
    act(() => _setInstallForTest(fakePrompt() as never, true));
    expect(screen.queryByRole("button", { name: "Установить приложение" })).toBeNull();
  });
  it("the notice: not on the first visit, on the second; «Не сейчас» hides it", () => {
    act(() => _setInstallForTest(fakePrompt() as never));
    const first = renderHook(() => useInstallNudgeAllowed(true));
    render(<InstallNudge />);
    expect(screen.queryByText(/Установите Navigator/)).toBeNull();
    first.unmount();
    cleanup();
    // a new tab of the same person: the second visit
    vi.stubGlobal("sessionStorage", storage());
    renderHook(() => useInstallNudgeAllowed(true));
    render(<InstallNudge />);
    expect(screen.getByText(/Установите Navigator/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Не сейчас" }));
    expect(screen.queryByText(/Установите Navigator/)).toBeNull();
  });
  it("the notice stays away while the navigator does not allow it (a tour, someone else's account)", () => {
    act(() => _setInstallForTest(fakePrompt() as never));
    localStorage.setItem("navigator.visits", "3");
    renderHook(() => useInstallNudgeAllowed(false));
    render(<InstallNudge />);
    expect(screen.queryByText(/Установите Navigator/)).toBeNull();
  });
});
