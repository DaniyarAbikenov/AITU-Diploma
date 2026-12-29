import { describe, expect, it } from "vitest";
import type { MoneyPlan } from "@/shared/api/types";
import type { LiveProps } from "@/shared/model/types";
import { liveStops } from "./live-stops";

const run = (dates: string[], expected: { date: string; name: string }[]) =>
  liveStops(
    { today: "2026-12-29", snap: { confirmedIncomes: [] } } as unknown as LiveProps,
    {
      asOf: "2026-12-29",
      expected: { items: expected.map((e) => ({ ...e, amount: 1000 })) },
    } as unknown as MoneyPlan,
    {
      horizon: "fixed",
      until: "2027-01-31",
      committed: dates.length * 10,
      payments: dates.map((date, i) => ({ date, amount: 10, name: `P${i}` })),
    } as unknown as NonNullable<MoneyPlan["plan"]>,
  );

describe("the route is in date order", () => {
  const pays = ["2027-01-01", "2027-01-03", "2027-01-07", "2027-01-10", "2027-01-11", "2027-01-12"];
  it("an expected payout before the payments stands before them", () => {
    const s = run(pays, [{ date: "2026-12-31", name: "Премия" }]);
    expect(s.map((x) => x.what)[1]).toBe("Премия");
  });
  it("an expected payout between payments stands between them", () => {
    const s = run(pays, [{ date: "2027-01-05", name: "Аванс" }]);
    expect(s.map((x) => x.what).slice(1, 4)).toEqual(["P0", "P1", "Аванс"]);
  });
  it("one after the folded payments stands after them", () => {
    const s = run(pays, [{ date: "2027-01-20", name: "Зарплата" }]);
    expect(s.findIndex((x) => x.kind === "more")).toBeLessThan(
      s.findIndex((x) => x.what === "Зарплата"),
    );
  });
});
