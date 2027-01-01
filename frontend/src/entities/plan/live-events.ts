/** One set of dated events for the feed, the month grid and the day dialog, so all three say the same. */
import { ru } from "@/shared/i18n/ru";
import { enteredAmount, monthlyDate, owedIn } from "@/shared/lib/safe-to-spend";
import { inTenge } from "@/shared/lib/plan-currency";
import { monthAt } from "@/shared/lib/plan-shares";
import { money, moneyIn } from "@/shared/model/model";
import type { DatedEvent } from "./PlanScreens";
import type { LiveProps } from "@/shared/model/types";

export type EventData = Pick<LiveProps, "obligations" | "incomes" | "planned" | "snap" | "today">;

export type MonthEvent = DatedEvent & {
  /** Waits for the user's confirmation, so no calculation counts it. */
  pending: boolean;
  /** Money that leaves and is still owed. */
  payment: boolean;
  /** The amount in tenge, with a minus for money that leaves; absent where the schedule shows no figure. */
  kzt?: number;
  /** The calendar date of a payout that comes before it, because it is a day off. */
  due?: string;
};

/** Within one date: payments first, then money coming in, then deposits that unlock. */
type Ordered = MonthEvent & { order: number };

const state = (confirmed: boolean) => (confirmed ? "" : " · ждёт подтверждения");

function plannedEvent(
  p: LiveProps["planned"][number],
  today: string,
  date: string = p.dueOn,
): Ordered {
  const out = p.direction === "expense";
  const done = p.status === "paid" || p.left <= 0;
  const overdue = !done && date < today;
  const part = !done && p.left < p.amount;
  const shown = part ? p.left : p.amount;
  return {
    key: `p${p.id}`,
    date,
    title: p.name,
    note: [
      "разовый платёж",
      done && "оплачена",
      overdue && "срок прошёл",
      part && `осталось из ${moneyIn(p.amount, p.currency)}`,
    ]
      .filter(Boolean)
      .join(" · "),
    amount: out ? moneyIn(-shown, p.currency) : `+${moneyIn(shown, p.currency)}`,
    positive: !out,
    kzt: (out ? -1 : 1) * inTenge(p, shown),
    dim: done,
    overdue,
    pending: false,
    payment: out && !done,
    // a yearly item comes back every year: it is cancelled in the payments list, not from a row
    cancelId: out && !done && p.repeat === "once" ? p.id : undefined,
    order: out ? 0 : 1,
  };
}

const sorted = (list: Ordered[]): MonthEvent[] =>
  list
    .sort((a, b) => a.date.localeCompare(b.date) || a.order - b.order)
    .map(({ order: _order, ...e }) => e);

/** Everything the schedule holds for a month (YYYY-MM). */
export function monthEvents(
  month: string,
  { obligations, incomes, planned, snap, today }: EventData,
): MonthEvent[] {
  const on = (day: number, m = month) => monthlyDate(+m.slice(0, 4), +m.slice(5, 7), day);
  const list: Ordered[] = [];
  // regular events say nothing about months before the current one: they may not have existed yet
  if (month >= today.slice(0, 7)) {
    for (const o of obligations) {
      if (o.rejected || !owedIn(o, month)) continue;
      const amount = o.rule ? o.rule.amountsByMonth?.[month] : enteredAmount(o, month);
      if (o.monthly?.[month] === 0) continue; // a month off the season
      const paid = !!o.markedPaid?.includes(month) || o.leftByMonth?.[month] === 0;
      list.push({
        key: `o${o.id}-${month}`,
        date: on(o.dayOfMonth),
        title: o.name,
        note: `обязательный платёж${paid ? " · оплачен" : state(o.confirmed)}`,
        // a rule without a figure for this month shows none rather than the typed one
        // a rule computes in tenge, the entered amount is in the payment's currency
        amount: amount == null ? "—" : o.rule ? money(-amount) : moneyIn(-amount, o.currency),
        kzt: amount == null ? undefined : -(o.rule ? amount : inTenge(o, amount)),
        dim: paid,
        pending: !o.confirmed,
        payment: !paid,
        order: 0,
      });
    }
    // a payout of the next month may come in this one: 1 May is a holiday, the money is here on 30 April
    const payouts = incomes.flatMap((i) =>
      [month, monthAt(`${month}-01`, 1)].map((m) => [i, m] as const),
    );
    for (const [i, period] of payouts) {
      const due = on(i.dayOfMonth, period);
      const date = i.paidOn?.[period] ?? due;
      if (date.slice(0, 7) !== month) continue;
      const seasonal = i.monthly?.[period];
      if (i.rejected || seasonal === 0) continue;
      const factor = seasonal != null && i.amount ? seasonal / i.amount : 1;
      const received = !!i.receipts?.some((r) => r.period.slice(0, 7) === period);
      const status = received
        ? "получен"
        : ru.live.home.incomeStatus[i.confirmed ? "confirmed" : "pending"].toLowerCase();
      list.push({
        key: `i${i.id}-${period}`,
        date,
        due: date === due ? undefined : due,
        title: i.name,
        note: `доход${i.amountMin != null ? ", минимум" : ""}${i.endsAt === period ? " · последний раз" : ""}${date === due ? "" : " · накануне выходного"} · ${status}`,
        amount: `+${moneyIn(Math.round((i.amountMin ?? i.amount) * factor), i.currency)}`,
        positive: true,
        kzt: inTenge(i, Math.round((i.amountMin ?? i.amount) * factor)),
        dim: received,
        pending: !i.confirmed,
        payment: false,
        order: 1,
      });
    }
  }
  for (const p of planned) {
    if (p.status === "cancelled") continue;
    if (p.dueOn.slice(0, 7) === month) list.push(plannedEvent(p, today));
    // a yearly item comes back in the same month of every later year
    else if (
      p.repeat === "yearly" &&
      month > p.dueOn.slice(0, 7) &&
      month.slice(5) === p.dueOn.slice(5, 7)
    )
      list.push(
        plannedEvent(
          { ...p, status: "planned", left: p.amount, paid: 0 },
          today,
          `${month}-${p.dueOn.slice(8)}`,
        ),
      );
  }
  for (const u of snap.unlocks)
    if (u.date.slice(0, 7) === month)
      list.push({
        key: `u${u.name}${u.date}`,
        date: u.date,
        title: ru.dep.unlockEvent(money(u.amount)),
        note: u.name,
        amount: "",
        pending: false,
        payment: false,
        order: 2,
      });
  return sorted(list);
}

/** Planned items of any month whose date has passed with money still left on them. */
export function overdueEvents({ planned, today }: EventData): MonthEvent[] {
  return sorted(
    planned
      .filter((p) => p.status !== "cancelled")
      .map((p) => plannedEvent(p, today))
      .filter((e) => e.overdue),
  );
}

/** Marks the nearest confirmed payment that is still owed from today on. */
export function markNext(events: MonthEvent[], today: string): MonthEvent[] {
  const next = events.find((e) => e.payment && !e.pending && e.date >= today);
  return events.map((e) => (e === next ? { ...e, next: true } : e));
}
