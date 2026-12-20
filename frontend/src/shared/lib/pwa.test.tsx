import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup } from "@testing-library/react";
import { ru } from "@/shared/i18n/ru";
import {
  _setPendingForTest,
  goBack,
  noteScreenChange,
  updateIfSafe,
  updatePending,
  watchRegistration,
} from "./pwa";
import { _resetSilentUpdateForTest, beginWrite, endWrite, noteTyping } from "./silent-update";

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

let reload: ReturnType<typeof vi.fn>;
const realLocation = window.location;

beforeEach(() => {
  reload = vi.fn();
  Object.defineProperty(window, "location", {
    value: { ...realLocation, reload },
    configurable: true,
  });
  vi.useFakeTimers();
});

afterEach(() => {
  cleanup();
  document.body.innerHTML = "";
  _setPendingForTest(undefined);
  _resetSilentUpdateForTest();
  Object.defineProperty(window, "location", { value: realLocation, configurable: true });
  vi.useRealTimers();
});

describe("updates of the installed app", () => {
  it("notices a new version only while an older one serves the page", () => {
    const onWaiting = vi.fn();
    const reg = fakeRegistration();
    watchRegistration(reg, () => true, onWaiting);
    const next = fakeWorker();
    reg.find(next);
    expect(onWaiting).not.toHaveBeenCalled();
    next.become("installed");
    expect(onWaiting).toHaveBeenCalledWith(next);
  });
  it("changes nothing on the very first install", () => {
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
  it("shows no «Обновить» question anywhere", () => {
    expect(JSON.stringify(ru.pwa)).not.toContain("Доступна новая версия");
  });
  it("takes over by itself at a quiet moment: the new version is switched on, nothing is asked", () => {
    const next = fakeWorker("installed");
    _setPendingForTest(next);
    expect(updatePending()).toBe(true);
    expect(updateIfSafe()).toBe(true);
    expect(next.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
    expect(updateIfSafe()).toBe(false); // asked once
  });
  it("does nothing while there is no new version", () => {
    expect(updateIfSafe()).toBe(false);
    expect(reload).not.toHaveBeenCalled();
  });
  it("only reloads the page when another tab already switched the new version on", () => {
    _setPendingForTest(null);
    updateIfSafe();
    updateIfSafe();
    expect(reload).toHaveBeenCalledTimes(1);
  });
  it("reloads anyway when the new version never answers", () => {
    _setPendingForTest(fakeWorker("installed"));
    updateIfSafe();
    expect(reload).not.toHaveBeenCalled();
    vi.advanceTimersByTime(10_000);
    expect(reload).toHaveBeenCalledTimes(1);
  });
  it("waits while a dialog is open or the cursor is in a field", () => {
    const next = fakeWorker("installed");
    _setPendingForTest(next);
    document.body.innerHTML = '<div role="dialog"></div>';
    expect(updateIfSafe()).toBe(false);
    document.body.innerHTML = '<input id="sum" />';
    (document.getElementById("sum") as HTMLInputElement).focus();
    expect(updateIfSafe()).toBe(false);
    expect(next.postMessage).not.toHaveBeenCalled();
    document.body.innerHTML = "";
    expect(updateIfSafe()).toBe(true);
  });
  it("keeps what was typed: waits until the person leaves the screen", () => {
    const next = fakeWorker("installed");
    _setPendingForTest(next);
    noteTyping();
    expect(updateIfSafe()).toBe(false);
    noteScreenChange();
    expect(next.postMessage).toHaveBeenCalledWith({ type: "SKIP_WAITING" });
  });
  it("waits until a save is done", () => {
    const next = fakeWorker("installed");
    _setPendingForTest(next);
    beginWrite();
    noteScreenChange();
    expect(next.postMessage).not.toHaveBeenCalled();
    endWrite();
    expect(updateIfSafe()).toBe(true);
  });
});

describe("«Назад» in an installed window", () => {
  it("goes into the app when the page is the first of the window, one step back otherwise", () => {
    const location = window.location;
    const assign = vi.fn();
    const back = vi.spyOn(window.history, "back").mockImplementation(() => {});
    const length = vi.spyOn(window.history, "length", "get");
    Object.defineProperty(window, "location", {
      value: { ...location, assign },
      configurable: true,
    });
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
