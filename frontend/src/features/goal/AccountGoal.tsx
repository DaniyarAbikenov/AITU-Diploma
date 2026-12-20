import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { Account } from "@/shared/api/types";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { GoalForm } from "./GoalForm";
import type { LiveGoal } from "@/shared/model/types";

const t = ru.live.goals;

/** The account's side of the goal link, on a «накопительный» account or a deposit: which goal its money is for. The
 * goal's side is GoalAccountPicker; both go through the same server rule (one account, one goal). */
export function AccountGoal({
  account,
  goal,
  goals,
  today,
  notify,
}: {
  account: Account;
  goal: LiveGoal | null;
  goals: LiveGoal[];
  today: string;
  notify: (m: string) => void;
}) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false),
    [creating, setCreating] = useState(false);
  const close = () => {
    setOpen(false);
    setCreating(false);
  };
  const link = useMutation({
    mutationFn: (goalId: string | null) => api.updateAccount(account.id, { goalId }),
    onSuccess: () => {
      for (const k of ["goals", "accounts", "moneyPlan", "resilience", "balance", "transactions"])
        qc.invalidateQueries({ queryKey: [k] });
      notify(ru.crud.saved);
      close();
    },
  });
  // a goal that reads another account is not offered: one account counts for one goal and the other way round
  const free = goals.filter((g) => !g.accountId || g.accountId === account.id);
  return (
    <div className="nv-account-goal">
      <span>{goal ? t.ofAccount(goal.name) : t.ofAccountNone}</span>
      <span aria-hidden="true"> · </span>
      <button type="button" className="nav-text-button" onClick={() => setOpen(true)}>
        {goal ? t.change : t.choose}
      </button>
      <Dialog open={open} onOpenChange={(v) => (v ? setOpen(true) : close())}>
        <DialogContent className="navigator nav-dialog" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{creating ? t.createForAccount : t.chooseTitle}</DialogTitle>
          </DialogHeader>
          {creating ? (
            <GoalForm
              today={today}
              notify={notify}
              initialAccountId={account.id}
              onDone={close}
              onCancel={() => setCreating(false)}
            />
          ) : (
            <>
              {account.kind === "deposit" && <p className="nav-small">{t.depositWarning}</p>}
              <div className="nv-goal-choices">
                {free.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    className="nav-secondary"
                    aria-pressed={g.id === goal?.id}
                    disabled={link.isPending}
                    onClick={() => (g.id === goal?.id ? close() : link.mutate(g.id))}
                  >
                    {g.name}
                  </button>
                ))}
                <button
                  type="button"
                  className="nav-secondary"
                  aria-pressed={!goal}
                  disabled={link.isPending}
                  onClick={() => (goal ? link.mutate(null) : close())}
                >
                  {t.withoutGoal}
                </button>
              </div>
              {!goal && (
                <button type="button" className="nav-text-button" onClick={() => setCreating(true)}>
                  {t.createForAccount}
                </button>
              )}
              {link.isError && (
                <p className="nav-error" role="alert">
                  {link.error.message}
                </p>
              )}
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
