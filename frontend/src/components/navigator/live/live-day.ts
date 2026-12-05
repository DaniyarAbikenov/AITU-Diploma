import { ru } from "@/i18n/ru";
import { enteredAmount, monthlyDate, owedIn } from "@/lib/safe-to-spend";
import { money } from "../model";
import type { DayEvent } from "../screens/DayDialog";
import type { LiveProps } from "./types";

type Data = Pick<LiveProps, "obligations" | "incomes" | "planned" | "snap" | "today">;

/** What the schedule holds for one date: the same events the calendar draws. */
export function liveDayEvents(
  date: string,
  { obligations, incomes, planned, snap, today }: Data,
): DayEvent[] {
  const month = date.slice(0, 7);
  const on = (day: number) => monthlyDate(+date.slice(0, 4), +date.slice(5, 7), day) === date;
  const pending = (confirmed: boolean) => (confirmed ? "" : " · ждёт подтверждения");
  const events: DayEvent[] = [];
  // regular events say nothing about months before the current one: they may not have existed yet
  if (month >= today.slice(0, 7)) {
    for (const o of obligations) {
      if (o.rejected || !owedIn(o, month) || !on(o.dayOfMonth)) continue;
      const amount = o.rule ? o.rule.amountsByMonth?.[month] : enteredAmount(o, month);
      events.push({
        key: `o${o.id}`,
        title: o.name,
        note: `обязательный платёж${pending(o.confirmed)}`,
        // a rule without a figure for this month shows none rather than the typed one
        amount: amount == null ? "—" : money(-amount),
      });
    }
    for (const i of incomes) {
      if (i.rejected || !on(i.dayOfMonth)) continue;
      events.push({
        key: `i${i.id}`,
        title: i.name,
        note: `доход${i.amountMin != null ? ", нижняя граница" : ""} · ${ru.live.home.incomeStatus[i.confirmed ? "confirmed" : "pending"].toLowerCase()}`,
        amount: `+${money(i.amountMin ?? i.amount)}`,
        positive: true,
      });
    }
  }
  for (const p of planned) {
    if (p.status === "cancelled" || p.dueOn !== date) continue;
    const out = p.direction === "expense";
    events.push({
      key: `p${p.id}`,
      title: p.name,
      note: `плановая статья${p.status === "paid" ? " · оплачена" : ""}`,
      amount: out ? money(-p.amount) : `+${money(p.amount)}`,
      positive: !out,
    });
  }
  for (const u of snap.unlocks)
    if (u.date === date)
      events.push({
        key: `u${u.name}`,
        title: ru.dep.unlockEvent(money(u.amount)),
        note: u.name,
        amount: "",
      });
  return events;
}
