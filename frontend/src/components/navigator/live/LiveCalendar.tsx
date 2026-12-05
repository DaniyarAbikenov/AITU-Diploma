import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { IncomeIn, IncomeSource } from "@/api/types";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ru } from "@/i18n/ru";
import { formatDay, formatMonth } from "@/lib/navigator-live";
import { compact, money } from "../model";
import { enteredAmount, monthlyDate, owedIn } from "@/lib/safe-to-spend";
import { DayButton } from "../screens/DayButton";
import { CalendarScreen, type CalendarCell } from "../screens/CalendarScreen";
import { Panel } from "../shared";
import { IncomesPanel, ObligationsPanel, PlannedPanel } from "./LivePayments";
import type { LiveProps } from "./types";

const t = ru.live.calendar;
export function LiveCalendar({
  obligations,
  incomes,
  planned,
  accounts,
  today,
  snap,
  notify,
}: LiveProps) {
  const [offset, setOffset] = useState(0),
    [editing, setEditing] = useState<IncomeSource | "new" | null>(null);
  let y = +today.slice(0, 4),
    m = +today.slice(5, 7) + offset;
  y += Math.floor((m - 1) / 12);
  m = ((m - 1) % 12) + 1;
  const monthKey = `${y}-${String(m).padStart(2, "0")}`;
  type Item = CalendarCell & { day: number; note: string; pending: boolean; payment: boolean };
  const items: Item[] = [];
  const put = (day: number, item: Omit<Item, "day">) => items.push({ day, ...item });
  const state = (confirmed: boolean) => (confirmed ? "" : " · ждёт подтверждения");
  const incomeState = (confirmed: boolean) =>
    ` · ${ru.live.home.incomeStatus[confirmed ? "confirmed" : "pending"].toLowerCase()}`;
  for (const i of incomes.filter((x) => !x.rejected))
    put(+monthlyDate(y, m, i.dayOfMonth).slice(8), {
      key: "i" + i.id,
      name: i.name,
      note: `доход${i.amountMin != null ? ", нижняя граница" : ""}${incomeState(i.confirmed)}`,
      amount: `+${money(i.amountMin ?? i.amount)}`,
      positive: true,
      pending: !i.confirmed,
      payment: false,
    });
  for (const o of obligations.filter((x) => !x.rejected && owedIn(x, monthKey))) {
    const amount = o.rule ? o.rule.amountsByMonth?.[monthKey] : enteredAmount(o, monthKey);
    put(+monthlyDate(y, m, o.dayOfMonth).slice(8), {
      key: "o" + o.id,
      name: o.name,
      note: `обязательный платёж${state(o.confirmed)}`,
      // a rule that has no figure for this month shows none rather than the typed one
      amount: amount == null ? "—" : money(-amount),
      pending: !o.confirmed,
      payment: true,
    });
  }
  for (const pl of planned.filter(
    (x) => x.status !== "cancelled" && x.dueOn.slice(0, 7) === monthKey,
  )) {
    const out = pl.direction === "expense";
    put(+pl.dueOn.slice(8), {
      key: "p" + pl.id,
      name: pl.name,
      note: `плановая статья${pl.status === "paid" ? " · оплачена" : ""}`,
      amount: out ? money(-pl.amount) : `+${money(pl.amount)}`,
      positive: !out,
      pending: pl.status !== "paid",
      payment: out && pl.status !== "paid",
    });
  }
  for (const u of snap.unlocks.filter((x) => x.date.slice(0, 7) === monthKey))
    put(+u.date.slice(8), {
      key: "u" + u.name + u.date,
      name: ru.dep.unlockEvent(compact(u.amount)),
      note: u.name,
      pending: false,
      payment: false,
    });
  items.sort((a, b) => a.day - b.day);
  const date = (day: number) => `${monthKey}-${String(day).padStart(2, "0")}`;
  const nextPayment =
    items.find((x) => x.payment && !x.pending && date(x.day) >= today) ??
    items.find((x) => x.payment && date(x.day) >= today);
  const cells: Record<number, CalendarCell[]> = {};
  for (const x of items)
    (cells[x.day] ??= []).push({ key: x.key, name: `${x.pending ? "? " : ""}${x.name}` });
  return (
    <>
      <CalendarScreen
        title={formatMonth(monthKey)}
        prev={offset > 0 ? () => setOffset(offset - 1) : undefined}
        next={offset < 11 ? () => setOffset(offset + 1) : undefined}
        gridNote={t.gridNote}
        year={y}
        month={m}
        cells={cells}
        pendingDays={items.filter((x) => x.pending).map((x) => x.day)}
        events={items.map((x) => ({
          key: x.key,
          date: date(x.day),
          title: x.name,
          note: x.note,
          amount: x.amount ?? "",
          positive: x.positive,
          next: x === nextPayment,
        }))}
        empty={<p>В этом месяце событий нет.</p>}
      />
      {snap.unlocks.length > 0 && (
        <Panel title={ru.dep.unlockTitle}>
          <p className="nav-small">{ru.dep.unlockHint}</p>
          {snap.unlocks.map((u) => (
            <div className="nav-account" key={u.name + u.date}>
              <span>
                <DayButton date={u.date}>{formatDay(u.date)}</DayButton> · {u.name}
              </span>
              <strong>{ru.dep.unlockEvent(money(u.amount))}</strong>
            </div>
          ))}
        </Panel>
      )}
      <IncomesPanel incomes={incomes} onEdit={setEditing} notify={notify} />
      <ObligationsPanel obligations={obligations} notify={notify} />
      <PlannedPanel planned={planned} accounts={accounts} today={today} notify={notify} />
      <IncomeDialog
        value={editing}
        onClose={() => setEditing(null)}
        onSaved={() => {
          setEditing(null);
          notify(ru.crud.saved);
        }}
      />
    </>
  );
}

const num = (v: FormDataEntryValue | null) => (v === null || v === "" ? null : Number(v));

function IncomeDialog({
  value,
  onClose,
  onSaved,
}: {
  value: IncomeSource | "new" | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const qc = useQueryClient();
  const current = value && value !== "new" ? value : null;
  const save = useMutation({
    mutationFn: (v: IncomeIn) => (current ? api.updateIncome(current.id, v) : api.addIncome(v)),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["income"] });
      onSaved();
    },
  });
  const [error, setError] = useState("");
  return (
    <Dialog open={!!value} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="navigator nav-dialog">
        <DialogHeader>
          <DialogTitle>{current ? t.editIncome : t.addIncome}</DialogTitle>
          <DialogDescription>{t.incomeHint}</DialogDescription>
        </DialogHeader>
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            const v: IncomeIn = {
              name: String(f.get("name")).trim(),
              dayOfMonth: Number(f.get("day")),
              amount: Number(f.get("amount")),
              amountMin: num(f.get("min")),
              amountMax: num(f.get("max")),
            };
            if (v.amountMin != null && v.amountMax != null && v.amountMin > v.amountMax) {
              setError("Минимум больше максимума.");
              return;
            }
            setError("");
            save.mutate(v);
          }}
        >
          <label className="nav-field">
            {t.incomeName}
            <input
              name="name"
              required
              maxLength={200}
              defaultValue={current?.name ?? "Зарплата"}
            />
          </label>
          <label className="nav-field">
            {t.incomeDay}
            <input
              name="day"
              type="number"
              min={1}
              max={31}
              required
              defaultValue={current?.dayOfMonth}
            />
          </label>
          <label className="nav-field">
            {t.incomeAmount}
            <input
              name="amount"
              type="number"
              min={1}
              step={1}
              required
              defaultValue={current?.amount}
            />
          </label>
          <label className="nav-field">
            {t.incomeMin}
            <input
              name="min"
              type="number"
              min={1}
              step={1}
              defaultValue={current?.amountMin ?? ""}
            />
          </label>
          <label className="nav-field">
            {t.incomeMax}
            <input
              name="max"
              type="number"
              min={1}
              step={1}
              defaultValue={current?.amountMax ?? ""}
            />
          </label>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          {(error || save.isError) && (
            <p className="nav-error" role="alert">
              {error || save.error?.message}
            </p>
          )}
        </form>
      </DialogContent>
    </Dialog>
  );
}
