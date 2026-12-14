import { afterEach, describe, expect, it } from "vitest";
import { devLogsOn, logToText, setDevLogs, valueText, type CalcLogTree } from "./calc-log";

const log: CalcLogTree = {
  calcVersion: "explain-2",
  modelVersion: "m",
  today: "2026-12-14",
  timezone: "Asia/Almaty",
  ms: 1.5,
  steps: [
    {
      name: "safe_to_spend",
      output: 1000,
      ms: 0.4,
      steps: [
        {
          name: "liquid",
          output: 32981,
          inputs: { "Kaspi · Gold": { value: { kzt: 32981 }, source: "statement" } },
        },
        { name: "safe_daily", output: 1000, note: "floor" },
      ],
    },
  ],
};

describe("calc log", () => {
  afterEach(() => localStorage.clear());

  it("prints the tree with sources, nesting and the service line", () => {
    const text = logToText(log);
    expect(text.split("\n")[0]).toContain("2026-12-14 (Asia/Almaty)");
    expect(text).toContain("- safe_to_spend = 1000 (0.4 мс)");
    expect(text).toContain('  - liquid = 32981\n      Kaspi · Gold: {"kzt":32981} [statement]');
    expect(text).toContain("      # floor");
  });

  it("keeps the switch in localStorage", () => {
    expect(devLogsOn()).toBe(false);
    setDevLogs(true);
    expect(devLogsOn()).toBe(true);
    setDevLogs(false);
    expect(devLogsOn()).toBe(false);
  });

  it("shows empty values as a dash", () => {
    expect(valueText(null)).toBe("—");
    expect(valueText("a")).toBe("a");
  });
});
