import { describe, expect, it } from "vitest";
import type { CustomReport } from "@/shared/api/types";
import { bucketLabel, reportCsv, reportTitle } from "./words";

const d: CustomReport = {
  from: "2026-08-01",
  to: "2026-09-30",
  measure: "expense",
  group: "category",
  split: "month",
  buckets: ["2026-08", "2026-09"],
  rows: [{ key: "food", name: 'Продукты; "еда"', values: [90000, 80000], total: 170000 }],
  totals: [90000, 80000],
  total: 170000,
  asOf: "2026-10-20",
};

describe("report words", () => {
  it("names a month and the week that starts on a Monday", () => {
    expect(bucketLabel("2026-09", "month")).toBe("сен 2026");
    expect(bucketLabel("2026-09-21", "week")).toBe("21 сен");
  });

  it("titles the report by what is counted and how it is grouped", () => {
    expect(reportTitle(d)).toBe("Расходы по категориям");
  });

  it("writes the table as CSV with semicolons, quoting what needs it", () => {
    const lines = reportCsv(d).replace("\uFEFF", "").split("\n");
    expect(lines[0]).toBe("Категория;авг 2026;сен 2026;Итого");
    expect(lines[1]).toBe('"Продукты; ""еда""";90000;80000;170000');
    expect(lines[2]).toBe("Всего;90000;80000;170000");
  });
});
