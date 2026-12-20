import { formatDate } from "@/shared/lib/format";
import { money } from "@/shared/model/model";
import type { Stop } from "./PayHero";

/** Payment days drawn as separate stops; later ones are folded into one. */
const SHOWN_DAYS = 3;

type Dated = { date: string; amount: number; name?: string };

/** Payments sorted by date, as route stops: the nearest day is marked, the far ones are folded. */
export function paymentStops(payments: Dated[], today: string): Stop[] {
  const days: { date: string; items: Dated[] }[] = [];
  for (const p of payments) {
    if (days.at(-1)?.date === p.date) days.at(-1)!.items.push(p);
    else days.push({ date: p.date, items: [p] });
  }
  const total = (items: Dated[]) => items.reduce((a, p) => a + p.amount, 0);
  const stops = days.slice(0, SHOWN_DAYS).map(({ date, items }, i): Stop => ({
    key: date,
    date,
    kind: i === 0 ? "next" : "payment",
    when: `${date === today ? "Сегодня, " : ""}${formatDate(date)}`,
    flag: i === 0 ? (items.length > 1 ? "ближайшие платежи" : "ближайший платёж") : undefined,
    what: `${items[0].name ?? "Платёж"}${items.length > 1 ? ` и ещё ${items.length - 1}` : ""}`,
    amount: money(-total(items)),
  }));
  const later = days.slice(SHOWN_DAYS).flatMap((d) => d.items);
  if (later.length) {
    const from = formatDate(later[0].date),
      to = formatDate(later.at(-1)!.date);
    stops.push({
      key: "more",
      kind: "more",
      when: from === to ? from : `${from} – ${to}`,
      what: `Ещё платежи: ${later.length}`,
      amount: money(-total(later)),
    });
  }
  return stops;
}
