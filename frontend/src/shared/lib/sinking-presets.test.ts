import { describe, expect, it } from "vitest";
import type { PlannedPayment } from "@/shared/api/types";
import { plannedFromPresets, presentPresets } from "./sinking-presets";

describe("yearly presets", () => {
  it("builds yearly mandatory expenses and never guesses a missing amount or date", () => {
    const r = plannedFromPresets(["tuition", "insurance", "vehicle_tax"], {
      tuition: { amount: 2_000_000, dueOn: "2027-09-01" },
      insurance: { amount: null, dueOn: "2027-01-16" },
      vehicle_tax: { amount: 0, dueOn: "2027-12-31" },
    });
    expect(r.items).toEqual([
      {
        name: "Обучение",
        direction: "expense",
        amount: 2_000_000,
        dueOn: "2027-09-01",
        repeat: "yearly",
        mandatory: true,
        movable: false,
        category: "education",
      },
    ]);
    expect(r.missing).toEqual(["Страховка", "Налог на транспорт"]);
  });

  it("knows which presets are already in the plan", () => {
    const p = (name: string, repeat: "once" | "yearly", status = "planned") =>
      ({ name, repeat, direction: "expense", status }) as unknown as PlannedPayment;
    const have = presentPresets([
      p(" страховка ", "yearly"),
      p("Обучение", "once"),
      p("Техосмотр", "yearly", "cancelled"),
    ]);
    expect([...have]).toEqual(["insurance"]);
  });
});
