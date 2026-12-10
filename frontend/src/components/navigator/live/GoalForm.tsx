import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import { ru } from "@/i18n/ru";
import { MoneyInput } from "@/components/ui/money-input";
import { GoalAccountSelect } from "./GoalAccountPicker";

const t = ru.live.goals;

/** New goal: name (with suggestions), target, where the money lies, what is already saved (not asked when the goal
 * reads an account balance), monthly top-up and the deadline month. */
export function GoalForm({
  today,
  notify,
  onDone,
  onCancel,
  initialName = "",
  initialAccountId = "",
}: {
  today: string;
  notify: (m: string) => void;
  onDone: () => void;
  onCancel?: () => void;
  /** Prefilled from a proposal (a goal for a deposit found in a statement); the user can change everything. */
  initialName?: string;
  initialAccountId?: string;
}) {
  const qc = useQueryClient();
  const [name, setName] = useState(initialName);
  const [accountId, setAccountId] = useState(initialAccountId);
  const add = useMutation({
    mutationFn: api.addGoal,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["goals"] });
      setName("");
      setAccountId("");
      notify(ru.live.profile.saved);
      onDone();
    },
  });
  return (
    <>
      <div className="nav-actions">
        {t.suggestions.map((s) => (
          <button key={s} type="button" className="nav-secondary" onClick={() => setName(s)}>
            {s}
          </button>
        ))}
      </div>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          add.mutate({
            name: String(f.get("name")).trim(),
            target: Number(f.get("target")),
            saved: accountId ? 0 : Number(f.get("saved") || 0),
            monthly: Number(f.get("monthly") || 0),
            deadline: String(f.get("deadline")),
            ...(accountId ? { accountId } : {}),
          });
        }}
      >
        <label className="nav-field">
          {t.name}
          <input
            name="name"
            required
            maxLength={200}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="nav-field">
          {t.target}
          <MoneyInput name="target" min={1} step={1} required />
        </label>
        <GoalAccountSelect value={accountId} onChange={setAccountId} />
        {!accountId && (
          <label className="nav-field">
            {t.saved}
            <MoneyInput name="saved" min={0} step={1} placeholder="0" />
          </label>
        )}
        <label className="nav-field">
          {t.monthly}
          <MoneyInput name="monthly" min={0} step={1} />
        </label>
        <label className="nav-field">
          {t.deadline}
          <input name="deadline" type="month" required min={today.slice(0, 7)} />
        </label>
        <div className="nav-actions">
          <button className="nav-primary" disabled={add.isPending}>
            {ru.common.save}
          </button>
          {onCancel && (
            <button type="button" className="nav-secondary" onClick={onCancel}>
              {ru.common.cancel}
            </button>
          )}
        </div>
        {add.isError && (
          <p className="nav-error" role="alert">
            {add.error.message}
          </p>
        )}
      </form>
    </>
  );
}
