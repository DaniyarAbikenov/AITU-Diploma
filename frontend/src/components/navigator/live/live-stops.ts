import type { MoneyPlan } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { formatDay } from "@/lib/navigator-live";
import { addDays, nextMonthly } from "@/lib/safe-to-spend";
import { inTenge } from "@/lib/plan-currency";
import { money } from "../model";
import type { Stop } from "../screens/PayHero";
import { paymentStops } from "../screens/stops";
import type { LiveProps } from "./types";

const t = ru.plan;
export const minus = (n: number) => (n ? `−${money(n)}` : money(0));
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
      what: "Текущие счета и наличные",
      amount: money(data.liquid ?? 0),
    },
  ];
  if (data.protected > 0)
    stops.push({
      key: "protected",
      kind: "info",
      when: "Уже отложено",
      what: t.protected,
      amount: minus(data.protected),
    });
  // The server gives only the total. Dated stops are shown when the dated list on this
  // device covers the same period and adds up to it; otherwise the total stands alone.
  const sts = snap.sts;
  if (sts && sts.until === p.until && sts.committed === p.committed && p.committed > 0)
    stops.push(...paymentStops(sts.payments, asOf));
  else
    stops.push({
      key: "committed",
      kind: p.committed > 0 ? "payment" : "info",
      when: `По ${formatDay(p.until)}`,
      what:
        p.committed > 0
          ? "Подтверждённые платежи за срок. Даты смотрите в «Плане»."
          : "Подтверждённых платежей за этот срок нет.",
      amount: p.committed > 0 ? minus(p.committed) : undefined,
    });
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
      when: `${formatDate(date)} · ${due.length ? "зафиксировано, " : ""}не входит в расчёт`,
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
