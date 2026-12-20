import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { goalAccountOptions } from "@/shared/lib/goal-accounts";
import { Select } from "@/shared/ui/select";

const t = ru.live.goals;

/** "Где лежат деньги": the user's accounts, deposits and savings first; one linked to another goal is disabled. */
export function GoalAccountSelect({
  goalId,
  value,
  onChange,
  name,
}: {
  goalId?: string;
  value: string;
  onChange: (id: string) => void;
  name?: string;
}) {
  const accounts = useQuery(q.accounts).data ?? [];
  const goals = useQuery(q.goals).data ?? [];
  const options = goalAccountOptions(accounts, goals, goalId);
  return (
    <label className="nav-field">
      {t.where}
      <Select name={name} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{t.noAccount}</option>
        {options.map((o) => (
          <option key={o.id} value={o.id} disabled={!!o.takenBy}>
            {o.takenBy ? `${o.label} — ${t.takenBy(o.takenBy)}` : o.label}
          </option>
        ))}
      </Select>
      <small className="nv-hint">{accounts.length ? t.whereHint : t.noAccounts}</small>
    </label>
  );
}

/** Link an existing goal to an account. */
export function GoalLinkForm({
  goalId,
  notify,
  onDone,
}: {
  goalId: string;
  notify: (m: string) => void;
  onDone: () => void;
}) {
  const qc = useQueryClient();
  const [accountId, setAccountId] = useState("");
  const link = useMutation({
    mutationFn: () => api.updateGoal(goalId, { accountId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["goals"] });
      notify(t.linked);
      onDone();
    },
  });
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (accountId) link.mutate();
      }}
    >
      <GoalAccountSelect goalId={goalId} value={accountId} onChange={setAccountId} />
      <div className="nav-actions">
        <button className="nav-primary" disabled={!accountId || link.isPending}>
          {t.linkSave}
        </button>
        <button type="button" className="nav-secondary" onClick={onDone}>
          {ru.common.cancel}
        </button>
      </div>
      {link.isError && (
        <p className="nav-error" role="alert">
          {link.error.message}
        </p>
      )}
    </form>
  );
}
