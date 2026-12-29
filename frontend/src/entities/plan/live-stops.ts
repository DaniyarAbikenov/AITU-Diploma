import type { MoneyPlan } from "@/shared/api/types";
import { formatDate } from "@/shared/lib/format";
import { formatDay } from "@/shared/lib/navigator-live";
import { addDays, nextMonthly } from "@/shared/lib/safe-to-spend";
import { inTenge } from "@/shared/lib/plan-currency";
import { money } from "@/shared/model/model";
import type { Stop } from "./PayHero";
import { paymentStops } from "./stops";
import type { LiveProps } from "@/shared/model/types";

type Plan = NonNullable<MoneyPlan["plan"]>;

/** The route of the working mode: dated stops appear only when they agree with the server total. */
export function liveStops({ snap, today }: LiveProps, data: MoneyPlan, p: Plan): Stop[] {
  // The figures are the server's as of its own date; it is "today" only when the dates match.
  const asOf = data.asOf;
  const stops: Stop[] = [
    {
      key: "today",
      kind: "today",
      date: asOf,
      when: asOf === today ? `Сегодня, ${formatDate(asOf)}` : `На ${formatDate(asOf)}`,
      what: "",
    },
  ];
  // the server's dated payments of the horizon (they add up to `committed`)
  if (p.committed > 0 && p.payments?.length) stops.push(...paymentStops(p.payments, asOf));
  else if (p.committed > 0)
    stops.push({
      key: "committed",
      kind: "payment",
      when: `По ${formatDay(p.until)}`,
      what: "Подтверждённые платежи за срок. Даты смотрите в «Плане».",
      amount: `−${money(p.committed)}`,
    });
  // expected payouts that are not confirmed yet: points, not counted in the limit; each stands among the payments by date
  const lastDated = stops.filter((x) => x.date).at(-1)?.date;
  // the folded «Ещё платежи» has no date of its own: it starts with the first payment after the last shown day
  const startOf = (x: Stop) =>
    x.kind === "more" ? p.payments?.find((y) => y.date > (lastDated ?? ""))?.date : x.date;
  for (const [n, x] of (data.expected?.items ?? []).entries()) {
    const at = stops.findIndex((y, i) => i > 0 && (startOf(y) ?? "") > x.date);
    stops.splice(at < 0 ? stops.length : at, 0, {
      key: `expected-${n}`,
      kind: "salary",
      date: x.date,
      when: `${formatDate(x.date)} · не подтверждён`,
      what: x.name,
      amount: `+${money(x.amount)}`,
    });
  }
  if (p.horizon === "income") {
    const date = addDays(p.until, 1);
    const due = snap.confirmedIncomes.filter(
      (i) => nextMonthly(addDays(asOf, 1), i.dayOfMonth) === date,
    );
    const ranged = due.some((i) => i.amountMin != null);
    stops.push({
      key: "income",
      date,
      kind: "salary",
      when: `${formatDate(date)} · в лимит не входит`,
      what: due.length ? due.map((i) => i.name).join(", ") : "Выплата дохода",
      // the cautious plan counts on the lower bound of each payout (FR-29)
      amount: due.length
        ? `${ranged ? "от " : "+"}${money(due.reduce((a, i) => a + inTenge(i, i.amountMin ?? i.amount), 0))}`
        : undefined,
    });
  } else
    stops.push({
      key: "end",
      kind: "salary",
      when: formatDate(p.until),
      what: "Конец расчётного срока",
    });
  return stops;
}
