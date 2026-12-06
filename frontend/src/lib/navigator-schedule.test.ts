import { describe, expect, it } from "vitest";
import {
  calendarMonth,
  initialNavigator,
  navMetrics,
  scheduledPayments,
  type NavigatorState,
} from "./navigator";

const withPayments = (
  payments: NavigatorState["payments"],
  patch: Partial<NavigatorState> = {},
): NavigatorState => ({ ...initialNavigator(), payments, ...patch });
const pay = (id: string, amount: number, firstDate: string) => ({
  id,
  name: id,
  amount,
  firstDate,
});
/** What the calendar says is due before the next salary. */
const calendarDue = (s: NavigatorState) =>
  calendarMonth(s, 0).events.filter((e) => e.amount < 0 && e.date <= navMetrics(s).until);

describe("Demo payment schedule", () => {
  it("derives the period, obligations and daily amount from the dated list", () => {
    const m = navMetrics(initialNavigator());
    expect(m).toMatchObject({
      days: 28,
      until: "2026-12-24",
      committed: 177900,
      free: 307100,
      daily: 10967,
      deficit: 0,
    });
    expect(m.payments.map((p) => [p.date, p.amount])).toEqual([
      ["2026-12-05", 145000],
      ["2026-12-10", 32900],
    ]);
  });
  it("shows in the calendar exactly the payments the card reserves", () => {
    const s = initialNavigator(),
      m = navMetrics(s),
      due = calendarDue(s);
    expect(due.map(({ id, date, amount }) => ({ id, date, amount: -amount }))).toEqual(
      m.payments.map(({ id, date, amount }) => ({ id, date, amount })),
    );
    expect(due.at(-1)!.balance).toBe(m.free);
  });
  it("follows a changed salary date and payment amount", () => {
    const s = withPayments(initialNavigator().payments, { nextSalaryDate: "2026-12-08" });
    expect(navMetrics(s)).toMatchObject({ days: 11, until: "2026-12-07", committed: 145000 });
    expect(calendarDue(s)).toHaveLength(1);
    expect(calendarMonth(s, 0).events.find((e) => e.id === "salary")?.date).toBe("2026-12-08");
  });
  it("counts today and the last day, but not payday itself", () => {
    const s = withPayments([
      pay("today", 1000, "2026-11-27"),
      pay("last", 2000, "2026-12-24"),
      pay("payday", 4000, "2026-12-25"),
    ]);
    expect(navMetrics(s).committed).toBe(3000);
    // A November payment stays visible in the first calendar view and in its balance.
    expect(calendarDue(s).map((e) => e.date)).toEqual(["2026-11-27", "2026-12-24"]);
    expect(calendarDue(s).at(-1)!.balance).toBe(navMetrics(s).free);
  });
  it("keeps every payment of a shared day and applies it before the salary", () => {
    const s = withPayments([pay("a", 1000, "2026-12-25"), pay("b", 2000, "2026-12-25")]);
    expect(calendarMonth(s, 0).events.map((e) => e.id)).toEqual(["b", "a", "salary"]);
  });
  it("repeats monthly across the year and clamps short months without drifting", () => {
    const dates = scheduledPayments([pay("end", 1, "2026-12-31")], "2026-11-27", "2027-03-31").map(
      (p) => p.date,
    );
    expect(dates).toEqual(["2026-12-31", "2027-01-31", "2027-02-28", "2027-03-31"]);
  });
  it("does not start a payment before its first unpaid date", () => {
    expect(scheduledPayments([pay("later", 1, "2027-02-05")], "2026-11-27", "2027-01-31")).toEqual(
      [],
    );
  });
});

describe("Not enough money", () => {
  it("shows zero per day, the missing amount and the risk in the calendar", () => {
    const s = withPayments([pay("big", 500000, "2026-12-05")]),
      m = navMetrics(s);
    expect(m).toMatchObject({ committed: 500000, free: 0, daily: 0, deficit: 15000 });
    expect(calendarDue(s).at(-1)!.balance).toBe(-15000);
  });
  it("is not a shortage when the balance covers payments exactly", () => {
    expect(navMetrics(withPayments([pay("all", 485000, "2026-12-05")]))).toMatchObject({
      daily: 0,
      free: 0,
      deficit: 0,
    });
  });
});

describe("No payments", () => {
  it("splits the whole balance over the days until the salary", () => {
    const s = withPayments([]);
    expect(navMetrics(s)).toMatchObject({
      payments: [],
      committed: 0,
      free: 485000,
      daily: Math.floor(485000 / 28),
      deficit: 0,
    });
    expect(calendarMonth(s, 0).events.map((e) => e.id)).toEqual(["salary"]);
  });
});
