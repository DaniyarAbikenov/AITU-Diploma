import { describe, expect, it } from "vitest";
import {
  accountAnchor,
  backTab,
  isAnchor,
  parseTarget,
  returnAddress,
  safeBack,
} from "./nav-target";

describe("exact addresses", () => {
  it("reads the view, its filters and the block after #", () => {
    expect(parseTarget("profile?section=finance#accounts")).toEqual({
      tab: "profile",
      extra: { section: "finance", focus: "accounts" },
    });
    expect(parseTarget("payments#needs")).toEqual({ tab: "payments", extra: { focus: "needs" } });
    expect(parseTarget("goals")).toEqual({ tab: "goals", extra: {} });
  });

  it("ignores a block that is not known", () => {
    expect(parseTarget("payments#<img>")).toEqual({ tab: "payments", extra: {} });
    expect(isAnchor("nowhere")).toBe(false);
  });

  it("names one account by its id", () => {
    expect(accountAnchor(12)).toBe("account-12");
    expect(isAnchor(accountAnchor("a1b2-c3"))).toBe(true);
    expect(isAnchor("account-")).toBe(false);
    expect(isAnchor("account-1 onclick")).toBe(false);
  });
});

describe("the way back of a flow", () => {
  it("keeps the screen and drops one-time parameters", () => {
    expect(
      returnAddress("/navigator", "?tab=home&mode=live&import=1&back=%2Fx", "home-operations"),
    ).toBe("/navigator?tab=home&mode=live&focus=home-operations");
    expect(returnAddress("/navigator", "", null)).toBe("/navigator");
  });

  it("returns only inside the navigator", () => {
    expect(safeBack("/navigator?tab=home")).toBe("/navigator?tab=home");
    expect(safeBack("/navigator")).toBe("/navigator");
    for (const bad of [
      "//evil.example/navigator",
      "https://evil.example/navigator",
      "javascript:alert(1)",
      "/navigatorx",
      "/admin",
      "/navigator?tab=home\\x",
      null,
      "",
      `/navigator?q=${"a".repeat(700)}`,
    ])
      expect(safeBack(bad)).toBeNull();
  });

  it("names the view it returns to", () => {
    expect(backTab("/navigator?tab=payments&focus=needs")).toBe("payments");
    expect(backTab("/navigator")).toBe("home");
  });
});
