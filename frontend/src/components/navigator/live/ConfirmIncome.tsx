import { useState } from "react";
import { api } from "@/api/client";
import type { IncomeIn, IncomeSource } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatDay } from "@/lib/navigator-live";
import { addDays, nextMonthly } from "@/lib/safe-to-spend";
import { FormError, Shell } from "./forms";
import { useWrite } from "./hooks";
import { pendingIncomes } from "./income-status";

const t = ru.live.home.expected;

type Props = {
  incomes: IncomeSource[];
  asOf: string;
  onClose: () => void;
  notify: (m: string) => void;
};

/** Fix an expected payout: the forecast amount and date are prefilled and can be changed. With nothing detected the
 * same form adds a payout. The app stores a monthly day, so the date is limited to the coming month. */
export function ConfirmIncomeDialog({ incomes, asOf, onClose, notify }: Props) {
  const pending = pendingIncomes(incomes, asOf);
  const [id, setId] = useState(pending[0]?.source.id ?? "");
  const chosen = pending.find((x) => x.source.id === id) ?? pending[0];
  return (
    <Shell open title={chosen ? t.title : t.addTitle} hint={t.hint} onClose={onClose}>
      {pending.length > 1 && (
        <label className="nav-field">
          {t.which}
          <select value={chosen!.source.id} onChange={(e) => setId(e.target.value)}>
            {pending.map(({ source, date }) => (
              <option key={source.id} value={source.id}>
                {source.name} · {formatDay(date)}
              </option>
            ))}
          </select>
        </label>
      )}
      <IncomeForm
        key={chosen?.source.id ?? "new"}
        source={chosen?.source}
        forecast={chosen?.date}
        asOf={asOf}
        onClose={onClose}
        notify={notify}
      />
    </Shell>
  );
}

function IncomeForm({
  source,
  forecast,
  asOf,
  onClose,
  notify,
}: Omit<Props, "incomes"> & { source?: IncomeSource; forecast?: string }) {
  // the cautious figure the plan would count (FR-29)
  const expected = source ? (source.amountMin ?? source.amount) : undefined;
  const [name, setName] = useState(source?.name ?? "");
  const [amount, setAmount] = useState(expected === undefined ? "" : String(expected));
  const [date, setDate] = useState(forecast ?? "");
  const first = addDays(asOf, 1);
  const last = nextMonthly(first, Number(asOf.slice(8)));
  const day = Number(date.slice(8));
  const ok = date >= first && date <= last;
  const save = useWrite(
    (v: IncomeIn): Promise<unknown> =>
      source
        ? api.updateIncome(source.id, {
            confirmed: true,
            dayOfMonth: v.dayOfMonth,
            // an untouched forecast keeps its range; a typed sum replaces it
            ...(v.amount === expected
              ? {}
              : { amount: v.amount, amountMin: null, amountMax: null }),
          })
        : api.addIncome(v),
    () => {
      onClose();
      notify(t.saved);
    },
  );
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (ok) save.mutate({ name: name.trim(), amount: Number(amount), dayOfMonth: day });
      }}
    >
      {!source && (
        <label className="nav-field">
          {t.name}
          <input required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
      )}
      <label className="nav-field">
        {t.amount}
        <input
          type="number"
          min={1}
          step="any"
          required
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
      </label>
      <label className="nav-field">
        {t.date}
        <input
          type="date"
          required
          min={first}
          max={last}
          value={date}
          onChange={(e) => setDate(e.target.value)}
        />
      </label>
      {date && (
        <p className="nav-small" role="status">
          {ok ? t.effect(day, formatDay(addDays(nextMonthly(first, day), -1))) : t.wrongDate}
        </p>
      )}
      <div className="nav-actions">
        <button className="nav-primary" disabled={save.isPending || (!!date && !ok)}>
          {t.save}
        </button>
        <button type="button" className="nav-secondary" onClick={onClose}>
          {ru.common.cancel}
        </button>
      </div>
      <FormError error={save.error} />
    </form>
  );
}
