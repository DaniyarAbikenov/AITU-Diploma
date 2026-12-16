// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { enableReminders } from "./push";

afterEach(() => vi.unstubAllGlobals());

describe("asking for reminders", () => {
  it("asks for nothing while the server has no key", async () => {
    expect(await enableReminders(null)).toBe("off");
  });
  it("says so where the browser has no push", async () => {
    expect(await enableReminders("AAAA")).toBe("unsupported");
  });
  it("subscribes nobody who refused", async () => {
    const getRegistration = vi.fn();
    vi.stubGlobal("navigator", { serviceWorker: { getRegistration } });
    vi.stubGlobal("PushManager", class {});
    vi.stubGlobal("Notification", { requestPermission: async () => "denied" });
    expect(await enableReminders("AAAA")).toBe("denied");
    expect(getRegistration).not.toHaveBeenCalled();
  });
});
