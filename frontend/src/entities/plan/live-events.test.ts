import { describe, expect, it } from "vitest";
import { markNext, monthEvents, overdueEvents, type EventData } from "./live-events";

const data = (extra: object) =>
  ({
    today: "2026-12-05",
    obligations: [],
    incomes: [],
    planned: [],
    snap: { unlocks: [] },
    ...extra,
  }) as unknown as EventData;
const pay = (id: string, dayOfMonth: number, extra: object = {}) => ({
  id,
  name: id,
  amount: 100,
  dayOfMonth,
  confirmed: true,
  ...extra,
});
const item = (id: string, dueOn: string, extra: object = {}) => ({
  id,
  name: id,
  dueOn,
  amount: 300,
  left: 300,
  status: "planned",
  direction: "expense",
  ...extra,
});

describe("a month ahead", () => {
  it("gives amounts in tenge, with a minus for payments, and brings yearly items back", () => {
    const events = monthEvents(
      "2027-05",
      data({
        obligations: [
          pay("rent", 3, { amount: 200 }),
          pay("usd", 4, { amount: 10, currency: "USD", rate: 500 }),
        ],
        incomes: [pay("salary", 20, { amount: 900 })],
        planned: [
          item("tax", "2026-05-15", { repeat: "yearly" }),
          item("trip", "2026-06-01", { repeat: "yearly" }),
        ],
      }),
    );
    expect(events.map((e) => [e.title, e.kzt])).toEqual([
      ["rent", -200],
      ["usd", -5000],
      ["tax", -300],
      ["salary", 900],
    ]);
  });
});

describe("one set of events", () => {
  it("orders by date, payments before incomes, and keeps unconfirmed ones marked", () => {
    const events = monthEvents(
      "2026-12",
      data({
        incomes: [{ ...pay("salary", 10), confirmed: false }],
        obligations: [pay("rent", 10), pay("net", 7)],
      }),
    );
    expect(events.map((e) => [e.title, e.pending])).toEqual([
      ["net", false],
      ["rent", false],
      ["salary", true],
    ]);
  });
  it("dims what is paid or received and marks the nearest payment still owed", () => {
    const events = markNext(
      monthEvents(
        "2026-12",
        data({
          obligations: [
            pay("past", 1),
            pay("paid", 6, { leftByMonth: { "2026-12": 0 } }),
            pay("guess", 7, { confirmed: false }),
            pay("next", 8),
          ],
          incomes: [pay("salary", 4, { receipts: [{ period: "2026-12-04" }] })],
        }),
      ),
      "2026-12-05",
    );
    expect(events.filter((e) => e.dim).map((e) => e.title)).toEqual(["salary", "paid"]);
    expect(events.filter((e) => e.next).map((e) => e.title)).toEqual(["next"]);
  });
  it("keeps an unpaid planned item of a past month as overdue, with what is left", () => {
    const planned = [
      item("tax", "2026-11-20", { left: 120 }),
      item("done", "2026-11-21", { status: "paid", left: 0 }),
      item("off", "2026-11-22", { status: "cancelled" }),
      item("later", "2026-12-20"),
    ];
    const late = overdueEvents(data({ planned }));
    expect(late.map((e) => e.title)).toEqual(["tax"]);
    expect(late[0].amount.replace(/\s/g, " ")).toBe("−120 ₸");
    expect(late[0].note).toContain("срок прошёл");
    expect(late[0].note).toContain("осталось из");
  });

  it("offers a cancel only on an unpaid one-off expense", () => {
    const events = monthEvents(
      "2026-12",
      data({
        planned: [
          item("trip", "2026-12-20", { repeat: "once" }),
          item("tax", "2026-12-21", { repeat: "yearly" }),
          item("paid", "2026-12-22", { repeat: "once", status: "paid", left: 0 }),
          item("gift", "2026-12-23", { repeat: "once", direction: "income" }),
        ],
      }),
    );
    expect(events.map((e) => [e.key, e.cancelId])).toEqual([
      ["ptrip", "trip"],
      ["ptax", undefined],
      ["ppaid", undefined],
      ["pgift", undefined],
    ]);
  });
  it("puts a salary due on a day off on the day it comes, also from the next month", () => {
    const salary = pay("salary", 1, {
      paidOn: { "2027-05": "2027-04-30" },
      receipts: [{ period: "2027-05-01" }],
    });
    const at = (month: string) =>
      monthEvents(month, data({ incomes: [salary] })).map((e) => [e.date, e.due, !!e.dim]);
    expect(at("2027-04")).toEqual([
      ["2027-04-01", undefined, false],
      ["2027-04-30", "2027-05-01", true],
    ]);
    expect(at("2027-05")).toEqual([]);
    expect(at("2027-06")).toEqual([["2027-06-01", undefined, false]]);
  });
});
