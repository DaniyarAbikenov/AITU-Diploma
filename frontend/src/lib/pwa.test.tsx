import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { UpdateBanner } from "@/components/UpdateBanner";
import { _setWaitingForTest, applyUpdate, goBack, watchRegistration } from "./pwa";

function fakeWorker(state: ServiceWorkerState = "installing") {
  const handlers: Array<() => void> = [];
  return {
    state,
    postMessage: vi.fn(),
    addEventListener: (_: string, l: () => void) => void handlers.push(l),
    become(next: ServiceWorkerState) {
      this.state = next;
      handlers.forEach((h) => h());
    },
  };
}
function fakeRegistration(waiting: ReturnType<typeof fakeWorker> | null = null) {
  let found: (() => void) | undefined;
  return {
    waiting,
    installing: null as ReturnType<typeof fakeWorker> | null,
    addEventListener: (_: string, l: () => void) => void (found = l),
    find(w: ReturnType<typeof fakeWorker>) {
      this.installing = w;
      found?.();
    },
  };
}

afterEach(() => {
  cleanup();
  _setWaitingForTest(null);
});

describe("updates of the installed app", () => {
  it("offers a new version only while an older one serves the page", () => {
    const onWaiting = vi.fn();
    const reg = fakeRegistration();
    watchRegistration(reg, () => true, onWaiting);
    const next = fakeWorker();
    reg.find(next);
    expect(onWaiting).not.toHaveBeenCalled();
    next.become("installed");
    expect(onWaiting).toHaveBeenCalledWith(next);
  });
  it("asks nothing on the very first install", () => {
    const onWaiting = vi.fn();
    const reg = fakeRegistration();
    watchRegistration(reg, () => false, onWaiting);
    const first = fakeWorker();
    reg.find(first);
    first.become("installed");
    expect(onWaiting).not.toHaveBeenCalled();
  });
  it("finds a version that was already waiting when the page opened", () => {
    const onWaiting = vi.fn();
    const waiting = fakeWorker("installed");
    watchRegistration(fakeRegistration(waiting), () => true, onWaiting);
    expect(onWaiting).toHaveBeenCalledWith(waiting);
  });
  it("shows «Доступна новая версия»; «Позже» hides it, nothing reloads by itself", () => {
    render(<UpdateBanner />);
    expect(screen.queryByText("Доступна новая версия")).toBeNull();
    act(() => _setWaitingForTest(fakeWorker("installed") as unknown as ServiceWorker));
    expect(screen.getByText("Доступна новая версия")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Позже" }));
    expect(screen.queryByText("Доступна новая версия")).toBeNull();
  });
  it("«Обновить» asks the waiting version to take over and reloads once when it does", () => {
    const next = fakeWorker("installed");
    const listeners: Array<() => void> = [];
    vi.stubGlobal("navigator", {
      ...navigator,
      serviceWorker: { addEventListener: (_: string, l: () => void) => void listeners.push(l) },
    });
    const reload = vi.fn();
    const location = window.location;
    Object.defineProperty(window, "location", { value: { ...location, reload }, configurable: true });
    try {
      _setWaitingForTest(next as unknown as ServiceWorker);
      applyUpdate();
      expect(next.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
      expect(reload).not.toHaveBeenCalled();
      listeners.forEach((l) => l());
      listeners.forEach((l) => l());
      expect(reload).toHaveBeenCalledTimes(1);
    } finally {
      Object.defineProperty(window, "location", { value: location, configurable: true });
      vi.unstubAllGlobals();
    }
  });
});

describe("«Назад» in an installed window", () => {
  it("goes into the app when the page is the first of the window, one step back otherwise", () => {
    const location = window.location;
    const assign = vi.fn();
    const back = vi.spyOn(window.history, "back").mockImplementation(() => {});
    const length = vi.spyOn(window.history, "length", "get");
    Object.defineProperty(window, "location", { value: { ...location, assign }, configurable: true });
    try {
      length.mockReturnValue(1);
      goBack();
      expect(assign).toHaveBeenCalledWith("/navigator");
      expect(back).not.toHaveBeenCalled();
      length.mockReturnValue(3);
      goBack();
      expect(back).toHaveBeenCalledTimes(1);
    } finally {
      Object.defineProperty(window, "location", { value: location, configurable: true });
      back.mockRestore();
      length.mockRestore();
    }
  });
});
