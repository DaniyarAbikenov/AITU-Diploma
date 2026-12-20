import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { Account } from "@/shared/api/types";
import { bankName, ru } from "@/shared/i18n/ru";
import { remindSnoozed, snoozeReminder, staleBalances } from "@/shared/lib/data-freshness";
import { formatDay } from "@/shared/lib/navigator-live";
import { MoneyInput } from "@/shared/ui/money-input";

const t = ru.remind;

/** A soft nudge on the overview: the balance of the oldest account is older than the threshold. Enter the new one
 * right here; "later" hides it until tomorrow. Nothing is sent outside the app. */
export function StaleReminder({
  accounts,
  today,
  userId,
  notify,
}: {
  accounts: Account[];
  today: string;
  userId: string;
  notify: (m: string) => void;
}) {
  const qc = useQueryClient();
  const [hidden, setHidden] = useState(() => remindSnoozed(userId, today));
  const save = useMutation({
    mutationFn: (v: { id: string; balance: number }) =>
      api.addCheckpoint(v.id, { balance: v.balance, asOf: today }),
    onSuccess: () => {
      ["accounts", "moneyPlan", "resilience", "balance", "capital"].forEach((k) =>
        qc.invalidateQueries({ queryKey: [k] }),
      );
      notify(t.saved);
    },
  });
  const list = staleBalances(accounts, today);
  if (hidden || !list.length) return null;
  const first = list[0];
  const label = `${bankName(first.account.bank)} · ${first.account.name}`;
  return (
    <section className="nav-panel nav-remind" aria-label={t.title} role="status">
      <h2>{t.title}</h2>
      <p className="nav-small">
        {first.daysOld === null
          ? t.unknown
          : t.text(formatDay(first.account.balanceAsOf!), first.daysOld)}
        {list.length > 1 ? ` (${label} и ещё ${list.length - 1})` : ` (${label})`}
      </p>
      <form
        className="nav-actions"
        onSubmit={(e) => {
          e.preventDefault();
          const v = String(new FormData(e.currentTarget).get("balance") ?? "").trim();
          if (v !== "") save.mutate({ id: first.account.id, balance: Number(v) });
        }}
      >
        <label className="nav-field">
          {t.account(first.account.name)}
          <MoneyInput name="balance" step={0.01} required />
        </label>
        <button className="nav-primary" disabled={save.isPending}>
          {t.save}
        </button>
        <button
          type="button"
          className="nav-text-button"
          onClick={() => {
            snoozeReminder(userId, today);
            setHidden(true);
          }}
        >
          {t.later}
        </button>
      </form>
      {save.isError && (
        <p className="nav-error" role="alert">
          {save.error.message}
        </p>
      )}
    </section>
  );
}
