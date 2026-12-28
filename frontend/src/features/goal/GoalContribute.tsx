import { useState } from "react";
import { DialogActions } from "@/shared/ui/dialog";
import { api } from "@/shared/api/client";
import type { Account } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { accountLabel } from "@/entities/account";
import { FormError, Shell } from "@/features/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import type { LiveGoal } from "@/shared/model/types";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";

const t = ru.live.goals;
const SAVING = ["savings", "deposit"];

/** Put money towards a goal: record a move between own accounts, or say that it is already set aside.
 * With `take` the same form takes money out of the goal: returns it to an account or just lowers the saved amount. */
export function ContributeDialog({
  take = false,
  goal,
  accounts,
  today,
  onClose,
  onProfile,
  notify,
}: {
  take?: boolean;
  goal: LiveGoal;
  accounts: Account[];
  today: string;
  onClose: () => void;
  onProfile: () => void;
  notify: (m: string) => void;
}) {
  const canMove = accounts.length > 1;
  const [mode, setMode] = useState<"transfer" | "word">(canMove ? "transfer" : "word");
  // a «накопительный» account is offered first, then a deposit, then the second account
  const target =
    accounts.find((a) => a.kind === "savings") ??
    accounts.find((a) => SAVING.includes(a.kind ?? "")) ??
    accounts[1];
  const current = accounts.find((a) => a.id !== target?.id && a.kind === "current") ?? accounts[0];
  // taking out goes the other way: from the saving account back to the current one
  const [from, setFrom] = useState(() => (take ? target : current)?.id);
  const [to, setTo] = useState(take ? current?.id : target?.id);
  const [requestId] = useState(() => `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
  const src = accounts.find((a) => a.id === from),
    dst = accounts.find((a) => a.id === to);
  const transfer = mode === "transfer" && canMove;
  const exchange =
    transfer && !!src && !!dst && (src.currency ?? "KZT") !== (dst.currency ?? "KZT");
  const left = Math.max(0, goal.target - goal.saved);
  const suggested = !take && left && goal.monthly ? Math.min(goal.monthly, left) : "";
  const save = useWrite(
    async (f: FormData): Promise<unknown> => {
      const amount = Number(f.get("amount")),
        date = String(f.get("date")),
        note = String(f.get("note") ?? "").trim() || null;
      if (!transfer)
        return (take ? api.addWithdrawal : api.addContribution)(goal.id, { amount, date, note });
      if (from === to) throw new Error(ru.dep.transferSame);
      const toAmount = f.get("toAmount");
      return api.createTransfer({
        fromAccountId: from!,
        toAccountId: to!,
        amount,
        toAmount: toAmount ? Number(toAmount) : null,
        date,
        note,
        goalId: goal.id,
        goalWithdraw: take || undefined,
        requestId,
      });
    },
    () => {
      onClose();
      notify(take ? t.takeDone : t.done);
    },
  );
  const select = (
    label: string,
    value: string | undefined,
    set: (v: string) => void,
    goalsFirst = false,
  ) => (
    <label className="nav-field">
      {label}
      <Select value={value} onChange={(e) => set(e.target.value)}>
        {[...accounts]
          .sort((x, y) =>
            goalsFirst ? Number(y.kind === "savings") - Number(x.kind === "savings") : 0,
          )
          .map((a) => (
            <option key={a.id} value={a.id}>
              {accountLabel(a)}
            </option>
          ))}
      </Select>
    </label>
  );
  return (
    <Shell
      open
      title={(take ? t.takeTitle : t.investTitle)(goal.name)}
      hint={take ? t.takeHint : t.investHint}
      onClose={onClose}
    >
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <p className="nav-small">
          {take ? t.savedNow(money(goal.saved)) : left ? t.left(money(left)) : t.reached}
        </p>
        <div className="nav-mode-switch" role="group">
          {(["transfer", "word"] as const).map((m) => (
            <button
              key={m}
              type="button"
              className={mode === m ? "active" : ""}
              aria-pressed={mode === m}
              onClick={() => setMode(m)}
            >
              {m === "transfer"
                ? take
                  ? t.takeByTransfer
                  : t.byTransfer
                : take
                  ? t.takeByWord
                  : t.byWord}
            </button>
          ))}
        </div>
        {mode === "transfer" && !canMove ? (
          <p className="nav-warning">
            {t.needAccounts}{" "}
            <button type="button" className="nav-text-button" onClick={onProfile}>
              {ru.tabs.profile}
            </button>
          </p>
        ) : (
          <>
            {!transfer && <p className="nav-small">{take ? t.takeByWordHint : t.byWordHint}</p>}
            {transfer && (
              <>
                {select(ru.dep.transferFrom, from, setFrom)}
                {select(ru.dep.transferTo, to, setTo, true)}
              </>
            )}
            <label className="nav-field">
              {exchange ? t.amountFrom(src!.currency ?? "KZT") : take ? t.takeAmount : t.amount}
              <MoneyInput
                name="amount"

                min={1}
                max={take && !exchange ? goal.saved : undefined}
                step={1}
                required
                inputMode="numeric"
                defaultValue={suggested}
              />
            </label>
            {exchange && (
              <label className="nav-field">
                {t.amountTo(dst!.currency ?? "KZT")}
                <MoneyInput name="toAmount" min={0.01} step={0.01} placeholder={ru.dep.byRate} />
                <span className="nav-small">{ru.dep.byRateHint}</span>
              </label>
            )}
            <label className="nav-field">
              {t.date}
              <DateInput name="date" required max={today} defaultValue={today} />
            </label>
            <label className="nav-field">
              {t.note}
              <input name="note" maxLength={200} />
            </label>
            <DialogActions>
              <button className="nav-primary" disabled={save.isPending}>
                {take ? t.takeSave : t.save}
              </button>
            </DialogActions>
          </>
        )}
        <FormError error={save.error} />
      </form>
    </Shell>
  );
}

export function ContributionHistory({
  goal,
  accounts,
  notify,
}: {
  goal: LiveGoal;
  accounts: Account[];
  notify: (m: string) => void;
}) {
  const remove = useWrite(
    (id: string) => api.deleteContribution(goal.id, id),
    () => notify(ru.crud.deleted),
  );
  const rows = goal.contributions ?? [];
  if (!rows.length) return null;
  const name = (id?: string | null) => {
    const a = accounts.find((x) => x.id === id);
    return a ? accountLabel(a) : "—";
  };
  return (
    <details>
      <summary>{t.history(rows.length)}</summary>
      {rows.map((c) => (
        <p key={c.id}>
          {formatDay(c.date)} · <strong>{money(c.amount)}</strong> ·{" "}
          {c.transactionId
            ? t.byTransferLine(name(c.fromAccountId), name(c.toAccountId))
            : c.amount < 0
              ? t.takenByWordLine
              : t.byWordLine}
          {c.note ? ` · ${c.note}` : ""}{" "}
          <button
            type="button"
            className="nav-text-button"
            disabled={remove.isPending}
            onClick={async () =>
              (await confirmed(c.amount < 0 ? t.cancelTakeConfirm : t.removeConfirm)) &&
              remove.mutate(c.id)
            }
          >
            {c.amount < 0 ? t.cancelTake : t.removeContribution}
          </button>
        </p>
      ))}
      <FormError error={remove.error} />
    </details>
  );
}
