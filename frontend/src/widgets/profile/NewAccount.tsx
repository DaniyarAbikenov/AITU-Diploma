import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api } from "@/shared/api/client";
import type { AccountCurrency, AccountKind } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { refreshMoney } from "@/shared/ui/hooks";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";
import { KINDS, CURRENCIES, opt, availabilityFrom, AvailabilityFields } from "./account-fields";

const t = ru.live.profile;

export function NewAccount({
  today,
  notify,
  balanceRequired = false,
  alwaysOpen = false,
  onDone,
  onCancel,
}: {
  today: string;
  notify: (m: string) => void;
  /** the balance is what the plan is built from: a form that is the main way in does not let it be skipped */
  balanceRequired?: boolean;
  /** shown as an open form (a card of its own), not behind a button */
  alwaysOpen?: boolean;
  /** called after the account is saved (the cards of the accounts step come back) */
  onDone?: () => void;
  /** a way back without saving; shown instead of «Отмена» of the collapsible form */
  onCancel?: () => void;
}) {
  const qc = useQueryClient();
  const [openState, setOpen] = useState(false);
  const open = openState || alwaysOpen;
  const [formKey, setFormKey] = useState(0);
  const create = useMutation({
    mutationFn: api.createAccount,
    onSuccess: () => {
      refreshMoney(qc);
      setOpen(false);
      setFormKey((k) => k + 1); // an always-open form starts empty for the next account
      notify(t.saved);
      onDone?.();
    },
  });
  if (!open)
    return (
      <button className="nav-secondary" onClick={() => setOpen(true)}>
        <Plus size={16} /> {t.addAccount}
      </button>
    );
  return (
    <form
      key={formKey}
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        create.mutate({
          bank: String(f.get("bank")).trim(),
          name: String(f.get("name")).trim(),
          kind: String(f.get("kind")) as AccountKind,
          currency: String(f.get("currency")) as AccountCurrency,
          balance: opt(f.get("balance")),
          balanceAsOf: String(f.get("asOf") || today),
          ...availabilityFrom(f),
        });
      }}
    >
      <label className="nav-field">
        {t.bank}
        <input
          name="bank"
          required
          maxLength={80}
          placeholder="Например, Наличные или Kaspi Bank"
        />
      </label>
      <label className="nav-field">
        {t.accountName}
        <input name="name" required maxLength={120} placeholder="Например, Kaspi Депозит" />
      </label>
      <label className="nav-field">
        {t.kind}
        <Select name="kind" defaultValue="current">
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {ru.accountKind[k]}
            </option>
          ))}
        </Select>
      </label>
      <label className="nav-field">
        {ru.fx.currency}
        <Select name="currency" defaultValue="KZT">
          {CURRENCIES.map((c) => (
            <option key={c} value={c}>
              {ru.fx.currencies[c]}
            </option>
          ))}
        </Select>
      </label>
      <label className="nav-field">
        {ru.fx.amountInAccount}
        <MoneyInput
          name="balance"
          step={0.01}
          required={balanceRequired}
          placeholder={balanceRequired ? undefined : ru.common.unknown}
        />
      </label>
      <label className="nav-field">
        {t.balanceDate}
        <DateInput name="asOf" max={today} defaultValue={today} />
      </label>
      <p className="nav-small">{ru.savings.kindHint}</p>
      <details>
        <summary>{ru.dep.availability}</summary>
        <AvailabilityFields />
      </details>
      <div className="nav-actions">
        <button className="nav-primary" disabled={create.isPending}>
          {ru.common.save}
        </button>
        {(!alwaysOpen || onCancel) && (
          <button
            type="button"
            className="nav-secondary"
            onClick={() => (onCancel ? onCancel() : setOpen(false))}
          >
            {ru.common.cancel}
          </button>
        )}
      </div>
      {create.isError && (
        <p className="nav-error" role="alert">
          {create.error.message}
        </p>
      )}
    </form>
  );
}
