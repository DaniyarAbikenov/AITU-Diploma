import { scheduledPayments } from "@/shared/lib/navigator";
import { money, type DemoTabProps } from "@/shared/model/model";
import { DayDialog, type DayEvent } from "@/entities/day/DayDialog";
import { demoOpRows } from "./demo-rows";

/** The day of the demo: operations from the local state and its fixed schedule. */
export function DemoDay({
  s,
  open,
  date,
  onClose,
}: Pick<DemoTabProps, "s" | "open"> & { date: string; onClose: () => void }) {
  const day = s.transactions.filter((t) => t.date === date);
  const sum = (kind: "income" | "expense") =>
    day.filter((t) => t.kind === kind).reduce((a, t) => a + t.amount, 0);
  const salary = { id: "salary", name: "Зарплата", amount: s.income, firstDate: s.nextSalaryDate };
  const events: DayEvent[] = [
    ...scheduledPayments(s.payments, date, date).map((p) => ({
      key: p.id,
      title: p.name,
      note: "обязательный платёж",
      amount: money(-p.amount),
    })),
    ...scheduledPayments([salary], date, date).map((p) => ({
      key: p.id,
      title: p.name,
      note: "доход",
      amount: `+${money(p.amount)}`,
      positive: true,
    })),
  ];
  return (
    <DayDialog
      date={date}
      onClose={onClose}
      rows={demoOpRows(day, open)}
      income={money(sum("income"))}
      expense={money(sum("expense"))}
      note={
        day.some((t) => t.kind === "transfer") && (
          <p className="nav-small">Переводы в цели в суммы не входят.</p>
        )
      }
      events={events}
    />
  );
}
