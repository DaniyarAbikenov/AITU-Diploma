import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import { ru } from "@/i18n/ru";
import { formatMonth } from "@/lib/navigator-live";
import { money } from "../model";
import { GoalsScreen } from "../screens/GoalsScreen";
import { Panel } from "../shared";
import { Missing, Preliminary } from "./common";
import { ContributeDialog, ContributionHistory } from "./GoalContribute";
import type { LiveGoal, LiveProps } from "./types";

const t = ru.live.goals;

/** Goals from /api/v1/goals only: no demo goals here, amounts and dates come from the user. */
export function LiveGoals({ goals, accounts, today, notify, go, snap }: LiveProps) {
  const onGoalAccounts = snap.onGoalAccounts;
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false),
    [name, setName] = useState(""),
    [investing, setInvesting] = useState<string | null>(null);
  const add = useMutation({
    mutationFn: api.addGoal,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["goals"] });
      setFormOpen(false);
      setName("");
      notify(ru.live.profile.saved);
    },
  });
  const remove = useMutation({
    mutationFn: api.deleteGoal,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["goals"] }),
  });
  const item = (g: LiveGoal) => ({
    id: g.id,
    name: g.name,
    saved: g.saved,
    target: g.target,
    lines: [
      <>
        {g.monthly > 0 ? `${money(g.monthly)} / мес.` : "Ежемесячный взнос не указан"} · срок{" "}
        {formatMonth(g.deadline)}
      </>,
      g.monthly > 0 ? (
        <>
          {t.eta(formatMonth(g.projection.etaMonth))} ·{" "}
          {g.projection.onTrack ? t.onTrack : t.offTrack} <Preliminary />
        </>
      ) : (
        <Missing>{t.noMonthly}</Missing>
      ),
      t.required(money(g.projection.requiredMonthly)),
      g.monthly > 0
        ? t.thisMonthOf(money(g.savedThisMonth ?? 0), money(g.monthly))
        : t.thisMonth(money(g.savedThisMonth ?? 0)),
      <ContributionHistory goal={g} accounts={accounts} notify={notify} />,
    ],
    actions: (
      <div className="nav-actions">
        <button className="nav-primary" onClick={() => setInvesting(g.id)}>
          {t.invest}
        </button>
        <button
          className="nav-text-button"
          onClick={() => {
            if (window.confirm(t.deleteConfirm(g.name))) remove.mutate(g.id);
          }}
        >
          <Trash2 size={14} /> {ru.common.delete}
        </button>
      </div>
    ),
  });
  return (
    <GoalsScreen
      summary={
        goals.length
          ? `Целей: ${goals.length} · накоплено ${money(goals.reduce((a, g) => a + g.saved, 0))}${
              onGoalAccounts > 0 ? ` · ${ru.savings.onGoalAccounts(money(onGoalAccounts))}` : ""
            }`
          : ""
      }
      actions={
        <button className="nav-primary" onClick={() => setFormOpen(true)}>
          <Plus size={17} /> {t.add}
        </button>
      }
      goals={goals.map(item)}
      empty={
        <Missing action={t.add} onAction={() => setFormOpen(true)}>
          {t.empty}
        </Missing>
      }
      below={
        <>
          {investing && (
            <ContributeDialog
              key={investing}
              goal={goals.find((g) => g.id === investing)!}
              accounts={accounts}
              today={today}
              onClose={() => setInvesting(null)}
              onProfile={() => go("profile")}
              notify={notify}
            />
          )}
          {formOpen && (
            <Panel title={t.add}>
              <div className="nav-actions">
                {t.suggestions.map((s) => (
                  <button
                    key={s}
                    type="button"
                    className="nav-secondary"
                    onClick={() => setName(s)}
                  >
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
                    saved: Number(f.get("saved") || 0),
                    monthly: Number(f.get("monthly") || 0),
                    deadline: String(f.get("deadline")),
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
                  <input name="target" type="number" min={1} step={1} required />
                </label>
                <label className="nav-field">
                  {t.saved}
                  <input name="saved" type="number" min={0} step={1} placeholder="0" />
                </label>
                <label className="nav-field">
                  {t.monthly}
                  <input name="monthly" type="number" min={0} step={1} />
                </label>
                <label className="nav-field">
                  {t.deadline}
                  <input name="deadline" type="month" required min={today.slice(0, 7)} />
                </label>
                <div className="nav-actions">
                  <button className="nav-primary" disabled={add.isPending}>
                    {ru.common.save}
                  </button>
                  <button
                    type="button"
                    className="nav-secondary"
                    onClick={() => setFormOpen(false)}
                  >
                    {ru.common.cancel}
                  </button>
                </div>
                {add.isError && (
                  <p className="nav-error" role="alert">
                    {add.error.message}
                  </p>
                )}
              </form>
            </Panel>
          )}
        </>
      }
    />
  );
}
