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
import { GoalForm } from "./GoalForm";
import type { LiveGoal, LiveProps } from "./types";

const t = ru.live.goals;

/** Goals from /api/v1/goals only: no demo goals here, amounts and dates come from the user. */
export function LiveGoals({ goals, accounts, today, notify, go, snap }: LiveProps) {
  const onGoalAccounts = snap.onGoalAccounts;
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false),
    [investing, setInvesting] = useState<string | null>(null);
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
              <GoalForm
                today={today}
                notify={notify}
                onDone={() => setFormOpen(false)}
                onCancel={() => setFormOpen(false)}
              />
            </Panel>
          )}
        </>
      }
    />
  );
}
