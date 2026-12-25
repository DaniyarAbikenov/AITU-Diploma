import { afterEach, describe, expect, it, vi } from "vitest";
import { done, tap } from "./haptics";

describe("haptics", () => {
  afterEach(() => {
    Reflect.deleteProperty(navigator, "vibrate");
  });
  it("vibrates briefly where it can", () => {
    const vibrate = vi.fn();
    Object.defineProperty(navigator, "vibrate", { value: vibrate, configurable: true });
    tap();
    done();
    expect(vibrate).toHaveBeenNthCalledWith(1, 8);
    expect(vibrate).toHaveBeenNthCalledWith(2, [10, 40, 14]);
  });
  it("does nothing without the API", () => {
    expect(() => tap()).not.toThrow();
  });
});

describe("haptics in Telegram", () => {
  it("uses the feedback of Telegram when there is one", () => {
    const impactOccurred = vi.fn();
    window.Telegram = { WebApp: { HapticFeedback: { impactOccurred } } } as never;
    tap();
    done();
    window.Telegram = undefined;
    expect(impactOccurred).toHaveBeenNthCalledWith(1, "light");
    expect(impactOccurred).toHaveBeenNthCalledWith(2, "medium");
  });
});
