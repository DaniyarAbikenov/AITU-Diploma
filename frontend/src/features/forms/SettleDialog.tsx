import { useState } from "react";
import { amountLabel } from "@/shared/lib/plan-currency";
import { useQuery } from "@tanstack/react-query";
import { useWrite } from "@/shared/ui/hooks";
import { api, q } from "@/shared/api/client";
import type { Account, PlannedPayment } from "@/shared/api/types";
import { DialogActions } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { addDays } from "@/shared/lib/safe-to-spend";
import { moneyIn } from "@/shared/model/model";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";
import { str, FormError, Shell, AccountSelect } from "./fields";

const c = ru.crud;

export function SettleDialog({
  item,
  accounts,
  today,
  onClose,
  notify,
}: {
  item: PlannedPayment | null;
  accounts: Account[];
  today: string;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const p = c.payments;
  const [mode, setMode] = useState<"new" | "link">("new");
  const from = item ? addDays(item.dueOn < today ? item.dueOn : today, -45) : today;
  const candidates = useQuery({ ...q.transactionsFor({ from, to: today }), enabled: !!item });
  const used = new Set(item?.settlements.map((s) => s.transactionId));
  const list = (candidates.data ?? []).filter(
    (t) =>
      !t.voided && !used.has(t.id) && (item?.direction === "income" ? t.amount > 0 : t.amount < 0),
  );
  const save = useWrite(
    (f: FormData) =>
      api.settlePlanned(item!.id, {
        amount: Number(f.get("amount")) || undefined,
        ...(mode === "link"
          ? { transactionId: str(f.get("tx")) }
          : { accountId: str(f.get("account")) || undefined, date: str(f.get("date")) }),
      }),
    () => {
      onClose();
      notify(c.saved);
    },
  );
  return (
    <Shell
      open={!!item}
      title={item ? p.payTitle(item.name) : ""}
      hint={p.payHint}
      onClose={onClose}
    >
      {item && (
        <form
          className="nav-form"
          key={item.id}
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(new FormData(e.currentTarget));
          }}
        >
          <p className="nav-small">{p.left(moneyIn(item.left, item.currency))}</p>
          <label className="nav-field">
            {amountLabel(p.payAmount, item.currency)}
            <MoneyInput
              name="amount"

              min={1}
              max={item.left}
              step={item.currency && item.currency !== "KZT" ? "any" : 1}
              required
              defaultValue={item.left}
            />
          </label>
          <div className="nav-mode-switch" role="group">
            {(["new", "link"] as const).map((m) => (
              <button
                key={m}
                type="button"
                className={mode === m ? "active" : ""}
                aria-pressed={mode === m}
                onClick={() => setMode(m)}
              >
                {m === "new" ? p.payNew : p.payLink}
              </button>
            ))}
          </div>
          {mode === "new" ? (
            <>
              <AccountSelect accounts={accounts} value={item.accountId} />
              <label className="nav-field">
                {c.tx.date}
                <DateInput name="date" required max={today} defaultValue={today} />
              </label>
            </>
          ) : list.length ? (
            <label className="nav-field">
              {p.payLink}
              <Select name="tx" required>
                {list.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.date} · {t.merchant} · {moneyIn(Math.abs(t.amount), t.currency)}
                  </option>
                ))}
              </Select>
            </label>
          ) : (
            <p className="nav-small">
              {candidates.isPending ? ru.common.loading : p.payNoCandidates}
            </p>
          )}
          <DialogActions>
            <button
              className="nav-primary"
              disabled={save.isPending || (mode === "link" && !list.length)}
            >
              {ru.common.save}
            </button>
            <FormError error={save.error} />
          </DialogActions>
        </form>
      )}
    </Shell>
  );
}
