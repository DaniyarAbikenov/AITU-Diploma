import { calendarMonth } from "@/shared/lib/navigator";
import type { DemoTabProps } from "@/shared/model/model";

/** December of the demo, taken from the same schedule "Dates" shows. */
export function december(s: DemoTabProps["s"]) {
  const { events, openingBalance } = calendarMonth(s, 0);
  const payments = events.filter((e) => e.amount < 0),
    incomes = events.filter((e) => e.amount > 0);
  const salaryAt = events.findIndex((e) => e.amount > 0);
  const beforeSalary = salaryAt < 0 ? events : events.slice(0, salaryAt);
  const lowest = beforeSalary.reduce<(typeof events)[number] | null>(
    (low, e) => (!low || e.balance < low.balance ? e : low),
    null,
  );
  return {
    events,
    payments,
    incomes,
    lowest,
    firstRisk: events.find((e) => e.balance < 0) ?? null,
    paid: -payments.reduce((a, e) => a + e.amount, 0),
    earned: incomes.reduce((a, e) => a + e.amount, 0),
    closing: events.at(-1)?.balance ?? openingBalance,
    openingBalance,
  };
}
