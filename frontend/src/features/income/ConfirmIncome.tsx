import { useState } from "react";
import { amountLabel } from "@/shared/lib/plan-currency";
import { DialogActions } from "@/shared/ui/dialog";
import { api } from "@/shared/api/client";
import type { Account, IncomeIn, IncomeSource, MoneyPlan } from "@/shared/api/types";
import { bankName, ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import { addDays, nextMonthly } from "@/shared/lib/safe-to-spend";
import { FormError, Shell } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";
import { pendingIncomes } from "@/entities/income/income-status";
import { PickReceipt, ReceiptLines } from "./IncomeReceipts";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";

const t = ru.live.home.expected;
const r = ru.receipts;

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
          <Select value={chosen!.source.id} onChange={(e) => setId(e.target.value)}>
            {pending.map(({ source, date }) => (
              <option key={source.id} value={source.id}>
                {source.name} · {formatDay(date)}
              </option>
            ))}
          </Select>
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
    <>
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
            <input
              required
              maxLength={200}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
        )}
        <label className="nav-field">
          {amountLabel(t.amount, source?.currency)}
          <MoneyInput
            min={1}
            step="any"
            required
            inputMode="decimal"
            value={amount}
            onValueChange={(v) => setAmount(v)}
          />
        </label>
        <label className="nav-field">
          {t.date}
          <DateInput required min={first} max={last} value={date} onValueChange={setDate} />
        </label>
        {date && (
          <p className="nav-small" role="status">
            {ok ? t.effect(day, formatDay(addDays(nextMonthly(first, day), -1))) : t.wrongDate}
          </p>
        )}
        <DialogActions>
          <button className="nav-primary" disabled={save.isPending || (!!date && !ok)}>
            {t.save}
          </button>
          <button type="button" className="nav-secondary" onClick={onClose}>
            {ru.common.cancel}
          </button>
          <FormError error={save.error} />
        </DialogActions>
      </form>
      {source && (
        <details className="nav-small">
          <summary>{r.optional}</summary>
          <ReceiptLines source={source} />
          <PickReceipt
            incomeId={source.id}
            onPicked={(linked) => notify(linked ? r.picked : r.unlinked)}
          />
        </details>
      )}
    </>
  );
}

type Due = NonNullable<MoneyPlan["expected"]>["items"][number];

type ReceiveProps = {
  items: Due[];
  accounts: Account[];
  asOf: string;
  onClose: () => void;
  notify: (m: string) => void;
};

/** A payout of today or of the last days has arrived: it is saved as an ordinary income operation, so the account
 * balance grows and the limit is recomputed by the same formula. */
export function ReceiveIncomeDialog({ items, accounts, asOf, onClose, notify }: ReceiveProps) {
  const [id, setId] = useState(items[0]?.id ?? "");
  const [byOperation, setByOperation] = useState(true);
  const item = items.find((x) => x.id === id) ?? items[0];
  return (
    <Shell open title={t.receiveTitle} hint={t.receiveHint} onClose={onClose}>
      {items.length > 1 && (
        <label className="nav-field">
          {t.which}
          <Select value={item.id} onChange={(e) => setId(e.target.value)}>
            {items.map((x) => (
              <option key={x.id} value={x.id}>
                {x.name} · {formatDay(x.date)}
              </option>
            ))}
          </Select>
        </label>
      )}
      {item && (
        <div className="nav-mode-switch" role="group" aria-label={t.receiveTitle}>
          {[true, false].map((m) => (
            <button
              key={String(m)}
              type="button"
              className={byOperation === m ? "active" : ""}
              aria-pressed={byOperation === m}
              onClick={() => setByOperation(m)}
            >
              {m ? r.byOperation : r.byHand}
            </button>
          ))}
        </div>
      )}
      {item && byOperation ? (
        <div className="nav-form">
          <PickReceipt
            key={item.id + item.date}
            incomeId={item.id}
            period={item.date}
            onPicked={(linked) => {
              if (!linked) return;
              onClose();
              notify(r.received);
            }}
          />
        </div>
      ) : !item || !accounts.length ? (
        <p className="nav-warning">{t.noAccount}</p>
      ) : (
        <ReceiveForm
          key={item.id}
          item={item}
          accounts={accounts}
          asOf={asOf}
          onClose={onClose}
          notify={notify}
        />
      )}
    </Shell>
  );
}

function ReceiveForm({
  item,
  accounts,
  asOf,
  onClose,
  notify,
}: Omit<ReceiveProps, "items"> & { item: Due }) {
  const [amount, setAmount] = useState(String(item.amount));
  const [date, setDate] = useState(item.date);
  const [accountId, setAccountId] = useState(accounts[0].id);
  const account = accounts.find((a) => a.id === accountId) ?? accounts[0];
  const save = useWrite(
    () =>
      api.createTx({
        accountId: account.id,
        date,
        amount: Number(amount),
        // the payout's name is how the server knows this payout has arrived
        merchant: item.name,
        kind: "income_salary",
      }),
    () => {
      onClose();
      notify(t.received);
    },
  );
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(undefined);
      }}
    >
      <label className="nav-field">
        {t.receiveAmount}
        <MoneyInput
          min={1}
          step="any"
          required
          inputMode="decimal"
          value={amount}
          onValueChange={(v) => setAmount(v)}
        />
      </label>
      <label className="nav-field">
        {t.receiveDate}
        <DateInput
          required
          // as early as the server looks for the operation
          min={addDays(item.date, -3)}
          max={asOf}
          value={date}
          onValueChange={setDate}
        />
      </label>
      <label className="nav-field">
        {t.account}
        <Select value={account.id} onChange={(e) => setAccountId(e.target.value)}>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {bankName(a.bank)} · {a.name}
            </option>
          ))}
        </Select>
      </label>
      {account.balanceAsOf && date <= account.balanceAsOf && (
        <p className="nav-warning" role="alert">
          {t.balanceCovers(formatDay(account.balanceAsOf))}
        </p>
      )}
      <p className="nav-small">{t.receiveEffect}</p>
      <DialogActions>
        <button className="nav-primary" disabled={save.isPending}>
          {t.save}
        </button>
        <button type="button" className="nav-secondary" onClick={onClose}>
          {ru.common.cancel}
        </button>
        <FormError error={save.error} />
      </DialogActions>
    </form>
  );
}
