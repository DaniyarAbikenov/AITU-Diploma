// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { flyXp } from "./xp-burst";

const sparks = () => document.querySelectorAll(".nv-xp-spark").length;
const motion = (reduced: boolean) =>
  vi.stubGlobal("matchMedia", () => ({ matches: reduced }) as MediaQueryList);

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("the coins of earned experience", () => {
  it("fly and clean up in less than a second", () => {
    vi.useFakeTimers();
    motion(false);
    flyXp(true);
    expect(sparks()).toBeGreaterThan(0);
    vi.advanceTimersByTime(999);
    expect(sparks()).toBe(0);
  });
  it("stay away when animations are off in the app or in the system", () => {
    motion(false);
    flyXp(false);
    expect(sparks()).toBe(0);
    motion(true);
    flyXp(true);
    expect(sparks()).toBe(0);
  });
});
