import { useQuery } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { ObligationCandidate } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { moneyIn } from "@/shared/model/model";
import { useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { Panel } from "@/shared/ui/shared";

const when = (c: ObligationCandidate) =>
  c.cadence === "weekly" ? ru.rest.pay.weekly(c.periods) : ru.rest.pay.monthly(c.periods);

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
    () => notify(ru.rest.pay.added),
  );
  const dismiss = useWrite(
    (c: ObligationCandidate) => api.dismissObligationCandidate(c.merchant, c.currency),
    () => notify(ru.rest.pay.dismissed),
  );
  const items = list.data ?? [];
  if (!items.length) return null;
  const busy = add.isPending || dismiss.isPending;
  return (
    <Panel title={ru.rest.pay.candTitle}>
      <p className="nav-small">{ru.rest.pay.candText}</p>
      <div className="nav-live-list">
        {items.map((c) => (
          <div className="nav-live-row nav-row-split" key={`${c.merchant}-${c.currency}`}>
            <div>
              <strong>{c.merchant}</strong>
              <p className="nav-small">
                {moneyIn(c.amount, c.currency)}, {when(c)}. {ru.rest.pay.last}:{" "}
                {formatDate(c.lastOn)}
                {c.cadence === "weekly"
                  ? `. ${ru.rest.pay.perMonth(moneyIn(c.monthlyAmount, c.currency))}`
                  : ""}
              </p>
            </div>
            <div className="nav-actions">
              <button className="nav-primary" disabled={busy} onClick={() => add.mutate(c)}>
                <Plus size={16} /> {ru.rest.pay.toPayments}
              </button>
              <IconAction
                icon={X}
                label={ru.rest.pay.notRegular}
                tip={ru.rest.pay.dismissTip(c.merchant)}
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
