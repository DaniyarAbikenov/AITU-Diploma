import { useState } from "react";
import { History, Landmark, Link2, Pencil, Plus, Trash2 } from "lucide-react";
import { api } from "@/shared/api/client";
import type { Decision, Obligation } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { anchorId, objectAnchor } from "@/shared/lib/nav-target";
import { formatMonth } from "@/shared/lib/navigator-live";
import { enteredAmount, todayIn } from "@/shared/lib/safe-to-spend";
import { AmountChangeLine, CloseButtons, useObligationChanges } from "@/features/plan-edit";
import { money, moneyIn } from "@/shared/model/model";
import { amountLabel } from "@/shared/lib/plan-currency";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { ObligationDialog, FormError } from "@/features/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { LinkDialog } from "@/features/matching";
import { openLoan } from "@/features/loan";
import { MarkPaidButton, PaymentHistoryDialog } from "@/features/plan-edit";
import { RuleLine } from "@/features/forms";
import { ObligationShares } from "@/features/plan-edit";
import { MoneyInput } from "@/shared/ui/money-input";
import { DecisionPill, FoundNote, DecisionButtons, InTenge } from "./decision";

const t = ru.live.calendar;

const p = ru.crud.payments;

function seasonRange(o: Obligation) {
  const year = Object.values(o.monthly ?? {}).slice(0, 12);
  const paid = year.filter((v) => v > 0);
  return ru.season.range(
    moneyIn(Math.min(...(paid.length ? paid : year)), o.currency),
    moneyIn(Math.max(...year), o.currency),
  );
}

/** Paid or partly paid this month by linked operations. */
function PaidPill({ o }: { o: Obligation }) {
  const month = todayIn().slice(0, 7);
  const left = o.leftByMonth?.[month];
  if (o.markedPaid?.includes(month))
    return <span className="nav-pill ok">{ru.paidMarks.pill}</span>;
  if (left == null) return null;
  return (
    <span className={`nav-pill ${left === 0 ? "ok" : "warn"}`}>
      {left === 0 ? ru.match.paid : ru.match.partial(money(left))}
    </span>
  );
}

/** The user's own amount for the current month, over the rule (empty = back to the rule). */
function MonthOverride({
  id,
  currency = "KZT",
  notify,
}: {
  id: string;
  currency?: string;
  notify: (m: string) => void;
}) {
  const month = todayIn().slice(0, 7);
  const save = useWrite(
    (amount: number | null) => api.setOverride("obligation", id, month, amount),
    () => notify(ru.crud.saved),
  );
  return (
    <details className="nav-small">
      <summary>{ru.rules.monthAmount}</summary>
      <form
        className="nav-actions"
        onSubmit={(e) => {
          e.preventDefault();
          const v = String(new FormData(e.currentTarget).get("amount") ?? "").trim();
          save.mutate(v === "" ? null : Number(v));
        }}
      >
        <label className="nav-field">
          {amountLabel(ru.rules.monthAmountField(month), currency)}
          <MoneyInput name="amount" min={0} step={currency === "KZT" ? 1 : "any"} />
        </label>
        <button className="nav-secondary" disabled={save.isPending}>
          {ru.common.save}
        </button>
      </form>
      <FormError error={save.error} />
    </details>
  );
}

/** Monthly obligations: confirm / reject detected ones, add, edit and delete (Calendar and Profile). */
export function ObligationsPanel({
  obligations,
  notify,
  month = todayIn().slice(0, 7),
}: {
  obligations: Obligation[];
  notify: (m: string) => void;
  /** the month the amounts are shown for (YYYY-MM) */
  month?: string;
}) {
  const [editing, setEditing] = useState<Obligation | "new" | null>(null),
    [linking, setLinking] = useState<string | null>(null),
    [showRejected, setShowRejected] = useState(false),
    [history, setHistory] = useState(false);
  const decide = useWrite(
    ({ id, d }: { id: string; d: Decision }) => api.decideObligation(id, d),
    () => notify(ru.crud.saved),
  );
  const remove = useWrite(
    (id: string) => api.deleteObligation(id),
    () => notify(ru.crud.deleted),
  );
  const [showClosed, setShowClosed] = useState(false);
  const changes = useObligationChanges(obligations, notify);
  const now = month === todayIn().slice(0, 7);
  const live = obligations.filter((o) => !o.rejected),
    active = live.filter((o) => !o.endsAt || o.endsAt >= month),
    closed = live.filter((o) => !!o.endsAt && o.endsAt < month),
    rejected = obligations.filter((o) => o.rejected);
  const row = (o: Obligation) => (
    <div
      className="nav-live-row nav-row-split"
      key={o.id}
      id={anchorId(objectAnchor("obligation", o.id))}
    >
      <div>
        <strong>{o.name}</strong> <DecisionPill r={o} /> {now && <PaidPill o={o} />}
        <p className="nav-small">
          {ru.obligationKind[o.kind]} · {t.monthly(o.dayOfMonth)}
          {o.payUntil ? ` · ${t.payUntil(o.payUntil)}` : ""}
          {o.startsAt && o.startsAt > month
            ? ` · ${ru.obChange.startsFrom(formatMonth(o.startsAt))}`
            : ""}
          {o.endsAt
            ? ` · ${o.endsAt < month ? ru.obChange.closedSince(formatMonth(o.endsAt)) : ru.rest.pay.until(formatMonth(o.endsAt))}`
            : ""}
          {o.season && o.monthly ? ` · ${seasonRange(o)}` : ""}
          {o.debtLeft != null ? ` · ${ru.rest.pay.debtLeft(moneyIn(o.debtLeft, o.currency))}` : ""}
        </p>
        {o.amountEstimated && !o.confirmed && !o.rejected && (
          <p className="nav-warning">{ru.imp.topup.estimatedRow}</p>
        )}
        <AmountChangeLine o={o} />
        <RuleLine rule={o.rule} />
        {now && o.rule && <MonthOverride id={o.id} currency={o.currency} notify={notify} />}
        {!o.rejected && !!(o.linkedOperations || o.matchRules?.length) && (
          <p className="nav-small">
            {ru.match.summary(o.linkedOperations ?? 0, o.matchRules?.length ?? 0)}
          </p>
        )}
      </div>
      <strong>
        {o.rule ? (
          (now ? o.rule.amountThisMonth : o.rule.amountsByMonth?.[month]) == null ? (
            "—"
          ) : (
            `−${money((now ? o.rule.amountThisMonth : o.rule.amountsByMonth?.[month]) ?? 0)}`
          )
        ) : (
          <>
            −{moneyIn(now ? o.amount : enteredAmount(o, month), o.currency)}
            <InTenge item={o} amount={now ? o.amount : enteredAmount(o, month)} />
          </>
        )}
      </strong>
      <div className="nav-actions">
        <DecisionButtons
          r={o}
          busy={decide.isPending}
          decide={(d) => decide.mutate({ id: o.id, d })}
          c={ru.paymentIcons.obligation}
        />
        <MarkPaidButton o={o} notify={notify} />
        {!o.rejected && (
          <IconAction
            icon={Link2}
            label={ru.match.open}
            tip={ru.paymentIcons.linkTip}
            onClick={() => setLinking(o.id)}
          />
        )}
        <CloseButtons o={o} changes={changes} />
        {!o.rejected && (o.kind === "credit" || o.kind === "installment") && (
          <IconAction
            icon={Landmark}
            label={ru.debts.loanWindow}
            tip={ru.debts.loanWindowTip}
            onClick={() => openLoan(o.id)}
          />
        )}
        <IconAction
          icon={Pencil}
          label={p.edit}
          tip={ru.paymentIcons.editTip}
          onClick={() => setEditing(o)}
        />
        <IconAction
          icon={Trash2}
          variant="danger"
          label={p.delete}
          tip={ru.paymentIcons.deleteTip}
          align="end"
          disabled={remove.isPending}
          onClick={async () =>
            (await confirmed(ru.obChange.deleteConfirm(o.name))) && remove.mutate(o.id)
          }
        />
      </div>
    </div>
  );
  return (
    <Panel
      anchor="obligations"
      title={p.obligationsTitle}
      action={
        <button className="nav-primary" onClick={() => setEditing("new")}>
          <Plus size={16} /> {p.add}
        </button>
      }
    >
      <ObligationShares obligations={obligations} month={month} />
      <FoundNote rows={active} hint={ru.paymentIcons.obligation.foundHint} />
      {active.length ? (
        <div className="nav-live-list">{active.map(row)}</div>
      ) : (
        <Missing action={p.add} onAction={() => setEditing("new")}>
          {p.emptyObligations}
        </Missing>
      )}
      {closed.length > 0 && (
        <>
          <button className="nav-text-button" onClick={() => setShowClosed(!showClosed)}>
            {ru.obChange.closedList(closed.length)}
          </button>
          {showClosed && <div className="nav-live-list">{closed.map(row)}</div>}
        </>
      )}
      {changes.dialogs}
      {rejected.length > 0 && (
        <>
          <button className="nav-text-button" onClick={() => setShowRejected(!showRejected)}>
            {t.showRejected(rejected.length)}
          </button>
          {showRejected && <div className="nav-live-list">{rejected.map(row)}</div>}
        </>
      )}
      <div className="nav-actions">
        <IconAction
          icon={History}
          label={ru.paidMarks.open}
          tip={ru.paymentIcons.historyTip}
          onClick={() => setHistory(true)}
        />
      </div>
      <FormError error={decide.error || remove.error} />
      <PaymentHistoryDialog
        open={history}
        onClose={() => setHistory(false)}
        onLink={(id) => {
          setHistory(false);
          setLinking(id);
        }}
        notify={notify}
      />
      <LinkDialog
        key={linking ?? "none"}
        obligation={live.find((o) => o.id === linking) ?? null}
        onClose={() => setLinking(null)}
        notify={notify}
      />
      <ObligationDialog value={editing} onClose={() => setEditing(null)} notify={notify} />
    </Panel>
  );
}
