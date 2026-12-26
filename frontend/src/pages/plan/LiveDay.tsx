import { Skel } from "@/shared/ui/Skel";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import type { Transaction } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { money } from "@/shared/model/model";
import { DayDialog } from "@/entities/day";
import { TxDialog } from "@/features/forms";
import { liveDayEvents } from "@/entities/day";
import { useRowCancel } from "@/features/plan-edit";
import { liveOpRows } from "@/entities/operation";
import type { LiveProps } from "@/shared/model/types";

/** The day of the working mode: operations of every account from the server. A row opens its editor. */
export function LiveDay({
  date,
  onClose,
  ...props
}: LiveProps & { date: string; onClose: () => void }) {
  const [picked, setPicked] = useState<Transaction | null>(null);
  const cancel = useRowCancel(props.notify);
  const query = useQuery(q.transactionsFor({ from: date, to: date }));
  const totalsQ = useQuery(q.transactionTotals({ from: date, to: date }));
  const totals = totalsQ.data ?? { income: 0, expense: 0, own: 0, unconverted: 0 };
  return (
    <>
      <DayDialog
        date={date}
        onClose={onClose}
        rows={liveOpRows(query.data ?? [], props.accounts, setPicked, cancel.expense)}
        income={money(totals.income)}
        expense={money(totals.expense)}
        note={
          (totals.own > 0 || totals.unconverted > 0) && (
            <p className="nav-small">
              {totals.own > 0 && "Переводы между своими счетами в суммы не входят."}
              {totals.unconverted > 0 && ` ${ru.fx.unconverted(totals.unconverted)}`}
            </p>
          )
        }
        state={
          query.isPending || totalsQ.isPending ? (
            <div
              className="nv-skel-stack"
              aria-busy="true"
              role="status"
              aria-label={ru.common.loading}
            >
              <Skel h={40} w="55%" />
              <Skel h={20} w="35%" />
            </div>
          ) : cancel.error ? (
            <p className="nav-error" role="alert">
              {cancel.error.message}
            </p>
          ) : query.isError ? (
            <p className="nav-error" role="alert">
              {query.error.message}
            </p>
          ) : undefined
        }
        events={liveDayEvents(date, props)}
        onCancelEvent={(e) => e.cancelId && cancel.planned(e.cancelId)}
      />
      <TxDialog
        key={picked?.id ?? "none"}
        tx={picked}
        open={!!picked}
        accounts={props.accounts}
        today={props.today}
        onClose={() => setPicked(null)}
        notify={props.notify}
      />
    </>
  );
}
