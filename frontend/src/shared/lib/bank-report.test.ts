import { describe, expect, it } from "vitest";
import type { BankReport } from "@/shared/api/types";
import { reportHtml } from "./bank-report";

const base: BankReport = {
  asOf: "2026-12-06",
  generatedOn: "2026-12-06",
  name: "Тест <b>",
  modelVersion: "fc-2.3.1",
  sections: ["income"],
  dataThrough: "2026-12-05",
  currency: "KZT",
};

describe("reportHtml", () => {
  it("names both chances only when there is a plan", () => {
    const resilience = { score: 50, pShortfall: 0.81, runwayMonths: 1, components: [] };
    const both = reportHtml({ ...base, resilience: { ...resilience, pShortfallPlan: 0 } });
    expect(both).toContain("по тратам</span><strong>81%");
    expect(both).toContain("по плану</span><strong>0%");
    expect(reportHtml({ ...base, resilience })).not.toContain("по плану");
  });
  it("has only the chosen sections, the date and the model", () => {
    const html = reportHtml({
      ...base,
      income: {
        items: [
          {
            name: "Зарплата",
            kind: "salary",
            amount: 400000,
            amountMin: null,
            amountMax: null,
            dayOfMonth: 1,
          },
          {
            name: "Родители",
            kind: "family_help",
            amount: 50000,
            amountMin: null,
            amountMax: null,
            dayOfMonth: 5,
          },
        ],
        monthly: 450000,
        monthlyLow: 450000,
      },
    });
    expect(html).toContain("Доходы");
    expect(html).toContain("Помощь родственников");
    expect(html).not.toContain("Капитал");
    expect(html).not.toContain("Обязательства");
    expect(html).not.toContain("fc-2");
    expect(html).not.toContain("модель ");
    expect(html).toContain("2026");
  });
  it("escapes what the user typed", () => {
    const html = reportHtml(base);
    expect(html).not.toContain("<b>");
    expect(html).toContain("&#60;b&#62;");
    expect(html).not.toContain("<script");
  });
  it("says so when the resilience cannot be estimated and keeps unknown capital unknown", () => {
    const html = reportHtml({
      ...base,
      sections: ["resilience", "capital"],
      resilience: null,
      capital: {
        accounts: [],
        assets: [],
        accountsTotal: null,
        assetsTotal: 0,
        liens: 0,
        total: null,
      },
    });
    expect(html).toContain("мало данных");
    expect(html).toContain("нет данных");
  });
});
