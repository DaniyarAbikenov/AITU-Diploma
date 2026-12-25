import { useState } from "react";
import { CheckCheck, Undo2 } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { Obligation, PaymentStatus } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatMonth } from "@/shared/lib/format";
import { formatDay } from "@/shared/lib/navigator-live";
import { owedIn, todayIn } from "@/shared/lib/safe-to-spend";
import { money } from "@/shared/model/model";
import { FormError, Shell } from "@/features/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { Select } from "@/shared/ui/select";
import { Loading } from "@/shared/ui/kit";
import { PeriodInput } from "@/shared/ui/PeriodInput";
import { shiftDay } from "@/shared/lib/date-input";
import type { Period } from "@/shared/lib/period";

const t = ru.paidMarks;
const OPEN: PaymentStatus[] = ["unpaid", "partial", "unknown"];

function useMark(notify: (m: string) => void) {
  return useWrite(
    ({ id, month, paid }: { id: string; month: string; paid: boolean }) =>
      api.markPaid(id, month, paid),
    () => notify(ru.crud.saved),
  );
}

/** Mark this month's payment as paid without an operation, or take the mark back. */
export function MarkPaidButton({ o, notify }: { o: Obligation; notify: (m: string) => void }) {
  const month = todayIn().slice(0, 7);
  const save = useMark(notify);
  const marked = !!o.markedPaid?.includes(month);
  if (!o.confirmed || o.rejected || (!marked && o.leftByMonth?.[month] === 0)) return null;
  if (!marked && !owedIn(o, month)) return null;
  return (
    <>
      <IconAction
        icon={marked ? Undo2 : CheckCheck}
        variant={marked ? "secondary" : "primary"}
        label={marked ? t.unmark : t.mark}
        tip={marked ? ru.paymentIcons.unmarkTip : ru.paymentIcons.markTip}
        disabled={save.isPending}
        onClick={async () =>
          (marked || (await confirmed(t.confirm(o.name)))) &&
          save.mutate({ id: o.id, month, paid: !marked })
        }
      />
      <FormError error={save.error} />
    </>
  );
}

/** Past months: which payments were not found as paid. */
export function PaymentHistoryDialog({
  open,
  onClose,
  onLink,
  notify,
}: {
  open: boolean;
  onClose: () => void;
  onLink: (id: string) => void;
  notify: (m: string) => void;
}) {
  return (
    <Shell open={open} title={t.title} hint={t.hint} onClose={onClose}>
      {open && <History onLink={onLink} notify={notify} />}
    </Shell>
  );
}

function History({
  onLink,
  notify,
}: {
  onLink: (id: string) => void;
  notify: (m: string) => void;
}) {
  const today = todayIn();
  // any two days; the server counts whole months back from today, so it is asked for as many as reach the start
  const [period, setPeriod] = useState<Period>(() => ({
    from: shiftDay(`${today.slice(0, 7)}-01`, 0, -5),
    to: today,
  }));
  const [onlyOpen, setOnlyOpen] = useState(true);
  const months = Math.min(
    24,
    (+today.slice(0, 4) - +period.from.slice(0, 4)) * 12 +
      (+today.slice(5, 7) - +period.from.slice(5, 7)) +
      1,
  );
  const list = useQuery(q.paymentHistory(months));
  const save = useMark(notify);
  const shown = (list.data ?? [])
    .filter((m) => m.month >= period.from.slice(0, 7) && m.month <= period.to.slice(0, 7))
    .map((m) => ({ ...m, items: m.items.filter((x) => !onlyOpen || OPEN.includes(x.status)) }))
    .filter((m) => m.items.length);
  return (
    <div className="nav-form">
      <PeriodInput
        value={period}
        onChange={setPeriod}
        min={shiftDay(`${today.slice(0, 7)}-01`, 0, -23)}
        max={today}
        past
        today={today}
      />
      <label className="nav-checkbox">
        <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} />
        {t.onlyUnpaid}
      </label>
      <FormError error={list.error || save.error} />
      {list.isPending ? (
        <Loading rows={2} h={44} />
      ) : !shown.length ? (
        !list.isError && (
          <p className="nav-small">
            {list.data?.some((m) => m.items.length) ? t.allPaid : t.empty}
          </p>
        )
      ) : (
        shown.map((m) => (
          <section key={m.month}>
            <h3>{formatMonth(m.month)}</h3>
            {!m.coveredDays && <p className="nav-small">{t.noData}</p>}
            <ul className="nav-pick-list">
              {m.items.map((x) => (
                <li key={x.obligationId}>
                  <strong>{x.name}</strong>{" "}
                  <span
                    className={`nav-pill ${x.status === "paid" || x.status === "marked" ? "ok" : x.status === "unknown" || x.status === "upcoming" ? "off" : "warn"}`}
                  >
                    {t.status[x.status]}
                  </span>
                  <p className="nav-small">
                    {formatDay(x.date)} · {money(x.amount)}
                    {x.status === "partial" && ` · ${t.left(money(x.left))}`}
                  </p>
                  <div className="nav-actions">
                    {x.status === "marked" ? (
                      <button
                        type="button"
                        className="nav-text-button"
                        disabled={save.isPending}
                        onClick={() =>
                          save.mutate({ id: x.obligationId, month: m.month, paid: false })
                        }
                      >
                        {t.unmark}
                      </button>
                    ) : (
                      x.status !== "paid" && (
                        <>
                          <button
                            type="button"
                            className="nav-secondary"
                            disabled={save.isPending}
                            onClick={() =>
                              save.mutate({ id: x.obligationId, month: m.month, paid: true })
                            }
                          >
                            {t.mark}
                          </button>
                          <button
                            type="button"
                            className="nav-text-button"
                            onClick={() => onLink(x.obligationId)}
                          >
                            {t.link}
                          </button>
                        </>
                      )
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </div>
  );
}
