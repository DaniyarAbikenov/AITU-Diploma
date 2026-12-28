import { useQuery } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { ObligationCandidate } from "@/shared/api/types";
import { formatDate } from "@/shared/lib/format";
import { moneyIn } from "@/shared/model/model";
import { useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { Panel } from "@/shared/ui/shared";

const when = (c: ObligationCandidate) =>
  c.cadence === "weekly"
    ? `каждую неделю, ${c.periods} раза подряд`
    : `каждый месяц, ${c.periods} мес. подряд`;

/** Expenses that repeat a week or a month later for the same amount: the user picks which of them are regular
 * payments, so a forgotten subscription does not stay unnoticed. */
export function CandidatesPanel({ notify }: { notify: (m: string) => void }) {
  const list = useQuery(q.obligationCandidates);
  const add = useWrite(
    (c: ObligationCandidate) =>
      api.addObligation({
        name: c.merchant,
        kind: "subscription",
        amount: c.monthlyAmount,
        dayOfMonth: c.dayOfMonth,
        currency: c.currency,
      }),
    () => notify("Добавлено в платежи"),
  );
  const dismiss = useWrite(
    (c: ObligationCandidate) => api.dismissObligationCandidate(c.merchant, c.currency),
    () => notify("Больше не предлагаем"),
  );
  const items = list.data ?? [];
  if (!items.length) return null;
  const busy = add.isPending || dismiss.isPending;
  return (
    <Panel title="Похоже на регулярные платежи">
      <p className="nav-small">
        Эти траты повторились через неделю или месяц на ту же сумму. Выберите, что считать
        обязательным платежом: так не забудете про неиспользуемые подписки.
      </p>
      <div className="nav-live-list">
        {items.map((c) => (
          <div className="nav-live-row nav-row-split" key={`${c.merchant}-${c.currency}`}>
            <div>
              <strong>{c.merchant}</strong>
              <p className="nav-small">
                {moneyIn(c.amount, c.currency)}, {when(c)}. Последняя: {formatDate(c.lastOn)}
                {c.cadence === "weekly"
                  ? `. В месяц около ${moneyIn(c.monthlyAmount, c.currency)}`
                  : ""}
              </p>
            </div>
            <div className="nav-actions">
              <button className="nav-primary" disabled={busy} onClick={() => add.mutate(c)}>
                <Plus size={16} /> В платежи
              </button>
              <IconAction
                icon={X}
                label="Не регулярный платёж"
                tip={`Больше не предлагать «${c.merchant}»`}
                disabled={busy}
                onClick={() => dismiss.mutate(c)}
              />
            </div>
          </div>
        ))}
      </div>
    </Panel>
  );
}
