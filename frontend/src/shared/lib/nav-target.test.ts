import { describe, expect, it } from "vitest";
import {
  accountAnchor,
  backTab,
  isAnchor,
  parentAnchor,
  parseTarget,
  refTarget,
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

describe("rows of objects and numbers' references", () => {
  it("server targets of notifications are known blocks", () => {
    expect(parseTarget("payments#obligation-12")).toEqual({
      tab: "payments",
      extra: { focus: "obligation-12" },
    });
    expect(parseTarget("payments#planned-7").extra.focus).toBe("planned-7");
    expect(isAnchor("asset-3")).toBe(true);
    expect(isAnchor("forecast-summary")).toBe(true);
  });

  it("a missing row falls back to its list", () => {
    expect(parentAnchor("obligation-12")).toBe("obligations");
    expect(parentAnchor("goal-4")).toBe("goals-list");
    expect(parentAnchor("needs")).toBeNull();
  });

  it("every object of «Откуда это число» leads to its own row", () => {
    expect(refTarget("account", "5")).toEqual({
      tab: "profile",
      extra: { section: "finance", focus: "account-5" },
    });
    expect(refTarget("need", "9")).toEqual({ tab: "payments", extra: { focus: "needs" } });
    expect(refTarget("goal", "g1").extra.focus).toBe("goal-g1");
    expect(refTarget("income", null).extra.focus).toBe("incomes");
    expect(refTarget("setting", "insights").extra.focus).toBe("insight-settings");
    // whatever it names is a block the app knows
    for (const t of [
      "account",
      "asset",
      "setting",
      "need",
      "obligation",
      "income",
      "planned",
      "goal",
    ])
      expect(isAnchor(refTarget(t, "1").extra.focus)).toBe(true);
  });
});
