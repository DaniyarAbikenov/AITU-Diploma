import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { MoneyInput } from "@/shared/ui/money-input";
import { GoalAccountSelect } from "./GoalAccountPicker";
import { MonthInput } from "@/shared/ui/date-input";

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
            why: String(f.get("why") ?? "").trim() || null,
            ...(accountId ? { accountId, isReserve: f.get("isReserve") === "on" } : {}),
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
          <MonthInput name="deadline" required min={today.slice(0, 7)} />
        </label>
        <WhyField />
        {accountId && <ReserveField />}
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

/** «Зачем эта цель»: one phrase in the user's own words, optional, seen only by them. */
function WhyField({ defaultValue = "" }: { defaultValue?: string }) {
  return (
    <label className="nav-field">
      {t.why}
      <input
        name="why"
        maxLength={140}
        defaultValue={defaultValue}
        placeholder={t.whyPlaceholder}
      />
      <small className="nav-small">{t.whyHint}</small>
    </label>
  );
}

/** «Это моя подушка»: the goal's account stays in the calm reserve instead of being set aside for the goal. */
function ReserveField({ defaultChecked = false }: { defaultChecked?: boolean }) {
  return (
    <label className="nav-checkbox">
      <input type="checkbox" name="isReserve" defaultChecked={defaultChecked} />
      {t.reserveLabel}
      <small className="nav-small">{t.reserveHint}</small>
    </label>
  );
}

/** Change or clear the «зачем» of an existing goal (an empty field clears it). */
export function GoalWhyForm({
  goal,
  notify,
  onDone,
}: {
  goal: { id: string; why?: string | null; linked?: boolean; isReserve?: boolean };
  notify: (m: string) => void;
  onDone: () => void;
}) {
  const qc = useQueryClient();
  const save = useMutation({
    mutationFn: (v: { why: string | null; isReserve?: boolean }) => api.updateGoal(goal.id, v),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["goals"] });
      notify(t.whySaved);
      onDone();
    },
  });
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        save.mutate({
          why: String(f.get("why") ?? "").trim() || null,
          ...(goal.linked ? { isReserve: f.get("isReserve") === "on" } : {}),
        });
      }}
    >
      <WhyField defaultValue={goal.why ?? ""} />
      {goal.linked && <ReserveField defaultChecked={!!goal.isReserve} />}
      <div className="nav-actions">
        <button className="nav-primary" disabled={save.isPending}>
          {ru.common.save}
        </button>
        <button type="button" className="nav-secondary" onClick={onDone}>
          {ru.common.cancel}
        </button>
      </div>
      {save.isError && (
        <p className="nav-error" role="alert">
          {save.error.message}
        </p>
      )}
    </form>
  );
}
