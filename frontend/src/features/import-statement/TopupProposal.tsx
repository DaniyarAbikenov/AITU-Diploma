import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { ImportReport } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { todayIn } from "@/shared/lib/safe-to-spend";
import { moneyIn } from "@/shared/model/model";
import type { LiveProps } from "@/shared/model/types";
import { GoalForm } from "@/features/goal/GoalForm";

const t = ru.imp.topup;

/** What the import of a deposit that expects a monthly top-up (Otbasy) proposes: a goal tied to the deposit (link the
 * user's housing goal, or create «Квартира» with the deposit prefilled) and the monthly top-up as a payment of the
 * plan, confirmed where every found payment is confirmed. Nothing here is created without the user's click. */
export function TopupProposal({ report, go }: { report: ImportReport; go?: LiveProps["go"] }) {
  const qc = useQueryClient();
  const goal = report.goalProposal,
    pay = report.topupPayment;
  const [creating, setCreating] = useState(false),
    [done, setDone] = useState(false);
  const link = useMutation({
    mutationFn: (p: { goalId: string; accountId: string }) =>
      api.updateGoal(p.goalId, { accountId: p.accountId }),
    onSuccess: () => {
      qc.invalidateQueries();
      setDone(true);
    },
  });
  if (!goal && !pay) return null;
  return (
    <div className="nav-note" aria-label={t.title}>
      <p>
        <strong>{t.title}</strong>
      </p>
      <p className="nav-small">{t.savingsKind}</p>
      {goal &&
        (done ? (
          <p className="nav-small" role="status">
            {t.goalLinked}
          </p>
        ) : creating ? (
          <GoalForm
            today={todayIn()}
            notify={() => undefined}
            initialName={goal.name}
            initialAccountId={goal.accountId}
            onDone={() => {
              setCreating(false);
              setDone(true);
            }}
            onCancel={() => setCreating(false)}
          />
        ) : (
          <div className="nav-actions">
            {goal.goalId ? (
              <button
                type="button"
                className="nav-secondary"
                disabled={link.isPending}
                onClick={() => link.mutate({ goalId: goal.goalId!, accountId: goal.accountId })}
              >
                {t.linkGoal(goal.goalName ?? goal.name)}
              </button>
            ) : (
              <button type="button" className="nav-secondary" onClick={() => setCreating(true)}>
                {t.newGoal(goal.name)}
              </button>
            )}
          </div>
        ))}
      {link.isError && (
        <p className="nav-error" role="alert">
          {link.error.message}
        </p>
      )}
      {pay && (
        <>
          <p className="nav-small">
            {t.payment(moneyIn(pay.amount, pay.currency ?? "KZT"), pay.dayOfMonth)}
          </p>
          {pay.estimated && <p className="nav-warning">{t.estimated}</p>}
          {go && (
            <div className="nav-actions">
              <button
                type="button"
                className="nav-primary"
                onClick={() => go("payments", { focus: "obligations" })}
              >
                {t.openPayments}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
