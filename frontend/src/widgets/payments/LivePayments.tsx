import { offMonths } from "@/shared/lib/season";
import { useState } from "react";
import {
  History,
  Landmark,
  Link2,
  Pencil,
  Plus,
  Receipt,
  Trash2,
  Undo2,
  X,
  Ban,
} from "lucide-react";
import { api } from "@/shared/api/client";
import type {
  Account,
  Decision,
  IncomeSource,
  Obligation,
  PlannedPayment,
} from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { anchorId, objectAnchor } from "@/shared/lib/nav-target";
import { formatDay, formatMonth } from "@/shared/lib/navigator-live";
import { todayIn } from "@/shared/lib/safe-to-spend";
import {
  AmountChangeLine,
  CloseButtons,
  useObligationChanges,
} from "@/features/plan-edit/ObligationChanges";
import { compact, money, moneyIn } from "@/shared/model/model";
import { amountLabel, inTenge, isForeign } from "@/shared/lib/plan-currency";
import { DayButton } from "@/entities/day/DayButton";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { ObligationDialog, PlannedDialog, SettleDialog, FormError } from "@/features/forms/forms";
import { YearlyPresets } from "@/features/plan-edit/YearlyPresets";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { LinkDialog } from "@/features/matching/LinkDialog";
import { openLoan } from "@/features/loan/LoanDialog";
import { MarkPaidButton, PaymentHistoryDialog } from "@/features/plan-edit/PaymentHistory";
import { ReceiptLines, ReceiptsDialog } from "@/features/income/IncomeReceipts";
import { RuleLine } from "@/features/forms/RuleEditor";
import { IncomeShares, ObligationShares } from "@/features/plan-edit/PlanShares";
import { MoneyInput } from "@/shared/ui/money-input";

const t = ru.live.calendar;
const p = ru.crud.payments;

type Decidable = { confirmed: boolean; rejected?: boolean; detected?: boolean };
function seasonRange(o: Obligation) {
  const year = Object.values(o.monthly ?? {}).slice(0, 12);
  const paid = year.filter((v) => v > 0);
  return ru.season.range(
    moneyIn(Math.min(...(paid.length ? paid : year)), o.currency),
    moneyIn(Math.max(...year), o.currency),
  );
}

/** Only what the statement import found, or was left undecided, goes through a decision. What the user entered is confirmed at once. */
const proposed = (r: Decidable) => !!r.detected || !r.confirmed || !!r.rejected;
const status = (r: Decidable) => (r.rejected ? "rejected" : r.confirmed ? "confirmed" : "pending");

function DecisionPill({
  r,
  labels,
}: {
  r: Decidable;
  labels?: { pending: string; confirmed: string };
}) {
  if (!proposed(r)) return null;
  const s = status(r);
  return (
    <span className={`nav-pill ${s === "confirmed" ? "ok" : s === "rejected" ? "off" : "warn"}`}>
      {s === "rejected" ? t[s] : (labels ?? t)[s]}
    </span>
  );
}

const waitsForDecision = (r: Decidable) => !!r.detected && !r.confirmed && !r.rejected;

/** "Found in a statement": said once above the list, for all the proposals in it. */
function FoundNote({ rows, hint }: { rows: Decidable[]; hint: (n: number) => string }) {
  const n = rows.filter(waitsForDecision).length;
  return n ? <p className="nav-warning">{hint(n)}</p> : null;
}

/** Confirm and "not mine" exist only for proposals; the confirm stays a visible word, the rest are icons. */
function DecisionButtons({
  r,
  busy,
  decide,
  c,
}: {
  r: Decidable;
  busy: boolean;
  decide: (d: Decision) => void;
  c: typeof ru.paymentIcons.obligation;
}) {
  if (!proposed(r)) return null;
  return (
    <>
      {!r.confirmed && !r.rejected && (
        <button
          className="nav-primary"
          title={c.confirmTip}
          disabled={busy}
          onClick={() => decide({ confirmed: true })}
        >
          {c.confirm}
        </button>
      )}
      {r.rejected ? (
        <IconAction
          icon={Undo2}
          label={ru.common.restore}
          tip={c.restoreTip}
          disabled={busy}
          onClick={() => decide({ rejected: false })}
        />
      ) : (
        <IconAction
          icon={X}
          label={c.reject}
          tip={c.rejectTip}
          disabled={busy}
          onClick={() => decide({ rejected: true })}
        />
      )}
    </>
  );
}

/** The tenge equivalent under an amount in another currency. */
function InTenge({ item, amount }: { item: { currency?: string; rate?: number }; amount: number }) {
  if (!isForeign(item) || !item.rate) return null;
  return <span className="nav-small"> ≈ {money(Math.round(inTenge(item, amount)))}</span>;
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
}: {
  obligations: Obligation[];
  notify: (m: string) => void;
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
  const month = todayIn().slice(0, 7);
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
        <strong>{o.name}</strong> <DecisionPill r={o} /> <PaidPill o={o} />
        <p className="nav-small">
          {ru.obligationKind[o.kind]} · {t.monthly(o.dayOfMonth)}
          {o.payUntil ? ` · ${t.payUntil(o.payUntil)}` : ""}
          {o.startsAt && o.startsAt > month
            ? ` · ${ru.obChange.startsFrom(formatMonth(o.startsAt))}`
            : ""}
          {o.endsAt
            ? ` · ${o.endsAt < month ? ru.obChange.closedSince(formatMonth(o.endsAt)) : `до ${formatMonth(o.endsAt)}`}`
            : ""}
          {o.season && o.monthly ? ` · ${seasonRange(o)}` : ""}
          {o.debtLeft != null ? ` · остаток долга ${moneyIn(o.debtLeft, o.currency)}` : ""}
        </p>
        {o.amountEstimated && !o.confirmed && !o.rejected && (
          <p className="nav-warning">{ru.imp.topup.estimatedRow}</p>
        )}
        <AmountChangeLine o={o} />
        <RuleLine rule={o.rule} />
        {o.rule && <MonthOverride id={o.id} currency={o.currency} notify={notify} />}
        {!o.rejected && !!(o.linkedOperations || o.matchRules?.length) && (
          <p className="nav-small">
            {ru.match.summary(o.linkedOperations ?? 0, o.matchRules?.length ?? 0)}
          </p>
        )}
      </div>
      <strong>
        {o.rule ? (
          o.rule.amountThisMonth == null ? (
            "—"
          ) : (
            `−${money(o.rule.amountThisMonth)}`
          )
        ) : (
          <>
            −{moneyIn(o.amount, o.currency)}
            <InTenge item={o} amount={o.amount} />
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
      <ObligationShares obligations={obligations} />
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

const incomeAmount = (i: IncomeSource) =>
  i.amountMin != null && i.amountMax != null
    ? isForeign(i)
      ? t.range(moneyIn(i.amountMin, i.currency), moneyIn(i.amountMax, i.currency))
      : t.range(compact(i.amountMin), compact(i.amountMax))
    : moneyIn(i.amount, i.currency);

/** Income payouts (two a month and an amount range are allowed). */
export function IncomesPanel({
  incomes,
  onEdit,
  notify,
}: {
  incomes: IncomeSource[];
  onEdit: (i: IncomeSource | "new") => void;
  notify: (m: string) => void;
}) {
  const decide = useWrite(
    ({ id, d }: { id: string; d: Decision }) => api.decideIncome(id, d),
    () => notify(ru.crud.saved),
  );
  const remove = useWrite(
    (id: string) => api.deleteIncome(id),
    () => notify(ru.crud.deleted),
  );
  const [receiving, setReceiving] = useState<string | null>(null);
  return (
    <Panel
      anchor="incomes"
      title="Доходы"
      action={
        <button className="nav-primary" onClick={() => onEdit("new")}>
          <Plus size={16} /> {t.addIncome}
        </button>
      }
    >
      <IncomeShares incomes={incomes} />
      <FoundNote rows={incomes} hint={ru.paymentIcons.income.foundHint} />
      {incomes.length ? (
        <div className="nav-live-list">
          {incomes.map((i) => (
            <div
              className="nav-live-row nav-row-split"
              key={i.id}
              id={anchorId(objectAnchor("income", i.id))}
            >
              <div>
                <strong>{i.name}</strong> <DecisionPill r={i} labels={ru.live.home.incomeStatus} />
                {i.kind && i.kind !== "salary" && (
                  <span className="nav-pill">{ru.incomeKind[i.kind]}</span>
                )}
                <p className="nav-small">
                  {i.dayFrom ? t.monthlyRange(i.dayFrom, i.dayOfMonth) : t.monthly(i.dayOfMonth)}
                  {i.endsAt ? ` · ${ru.season.until(formatMonth(i.endsAt))}` : ""}
                  {offMonths(i.season).length
                    ? ` · ${ru.season.without(offMonths(i.season).join(", "))}`
                    : ""}
                </p>
                <ReceiptLines source={i} max={1} />
              </div>
              <strong className="nav-positive">
                {i.amountMin != null && i.amountMax != null ? (
                  <>
                    {incomeAmount(i)}
                    {isForeign(i) && !!i.rate && (
                      <span className="nav-small">
                        {" "}
                        ≈{" "}
                        {t.range(
                          money(Math.round(inTenge(i, i.amountMin))),
                          money(Math.round(inTenge(i, i.amountMax))),
                        )}
                      </span>
                    )}
                  </>
                ) : (
                  <>
                    +{incomeAmount(i)}
                    <InTenge item={i} amount={i.amount} />
                  </>
                )}
              </strong>
              <div className="nav-actions">
                <DecisionButtons
                  r={i}
                  busy={decide.isPending}
                  decide={(d) => decide.mutate({ id: i.id, d })}
                  c={ru.paymentIcons.income}
                />
                {!i.rejected && (
                  <IconAction
                    icon={Receipt}
                    label={`${ru.receipts.open}${i.receipts?.length ? ` (${i.receipts.length})` : ""}`}
                    tip={ru.paymentIcons.receiptsTip}
                    onClick={() => setReceiving(i.id)}
                  />
                )}
                <IconAction
                  icon={Pencil}
                  label={p.edit}
                  tip={ru.paymentIcons.editTip}
                  onClick={() => onEdit(i)}
                />
                <IconAction
                  icon={Trash2}
                  variant="danger"
                  label={p.delete}
                  tip={ru.paymentIcons.deleteTip}
                  align="end"
                  disabled={remove.isPending}
                  onClick={async () =>
                    (await confirmed(p.deleteIncomeConfirm(i.name))) && remove.mutate(i.id)
                  }
                />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <Missing action={t.addIncome} onAction={() => onEdit("new")}>
          {t.empty}
        </Missing>
      )}
      <FormError error={decide.error || remove.error} />
      <ReceiptsDialog
        key={receiving ?? "none"}
        source={incomes.find((i) => i.id === receiving) ?? null}
        onClose={() => setReceiving(null)}
        notify={notify}
      />
    </Panel>
  );
}

/** One-off and yearly planned items with partial payment. */
export function PlannedPanel({
  planned,
  accounts,
  today,
  notify,
}: {
  planned: PlannedPayment[];
  accounts: Account[];
  today: string;
  notify: (m: string) => void;
}) {
  const [editing, setEditing] = useState<PlannedPayment | "new" | null>(null),
    [paying, setPaying] = useState<PlannedPayment | null>(null);
  const update = useWrite(
    ({ id, cancelled }: { id: string; cancelled: boolean }) => api.updatePlanned(id, { cancelled }),
    () => notify(ru.crud.saved),
  );
  const remove = useWrite(
    (id: string) => api.deletePlanned(id),
    () => notify(ru.crud.deleted),
  );
  return (
    <Panel
      anchor="planned"
      title={p.plannedTitle}
      action={
        <button className="nav-primary" onClick={() => setEditing("new")}>
          <Plus size={16} /> {p.addPlanned}
        </button>
      }
    >
      {planned.length ? (
        <div className="nav-live-list">
          {planned.map((x) => {
            const overdue = x.status !== "cancelled" && x.left > 0 && (x.dueTo ?? x.dueOn) < today;
            return (
              <div
                className="nav-live-row nav-row-split"
                key={x.id}
                id={anchorId(objectAnchor("planned", x.id))}
              >
                <div>
                  <strong>{x.name}</strong>{" "}
                  <span
                    className={`nav-pill ${x.status === "paid" ? "ok" : x.status === "cancelled" ? "off" : "warn"}`}
                  >
                    {p.status[x.status]}
                  </span>
                  <p className="nav-small">
                    <DayButton date={x.dueOn}>{formatDay(x.dueOn)}</DayButton>
                    {x.dueTo ? ` – ${formatDay(x.dueTo)}` : ""} ·{" "}
                    {x.repeat === "yearly" ? p.yearly : p.once}
                    {x.mandatory ? ` · ${p.mandatory.toLowerCase()}` : ""}
                    {x.movable ? ` · ${p.movable.toLowerCase()}` : ""}
                    {x.status === "partial" ? ` · ${p.left(moneyIn(x.left, x.currency))}` : ""}
                  </p>
                  <RuleLine rule={x.rule} />
                  {overdue && <p className="nav-small nav-danger">{p.overdue}</p>}
                </div>
                <strong className={x.direction === "income" ? "nav-positive" : ""}>
                  {x.direction === "income" ? "+" : "−"}
                  {moneyIn(x.amount, x.currency)}
                  <InTenge item={x} amount={x.amount} />
                </strong>
                <div className="nav-actions">
                  {x.status !== "paid" && x.status !== "cancelled" && (
                    <button className="nav-primary" onClick={() => setPaying(x)}>
                      {p.pay}
                    </button>
                  )}
                  <IconAction
                    icon={Pencil}
                    label={p.edit}
                    tip={ru.paymentIcons.editTip}
                    onClick={() => setEditing(x)}
                  />
                  {x.status !== "paid" && (
                    <IconAction
                      icon={x.status === "cancelled" ? Undo2 : Ban}
                      label={x.status === "cancelled" ? p.uncancel : p.cancel}
                      tip={
                        x.status === "cancelled"
                          ? ru.paymentIcons.uncancelTip
                          : ru.paymentIcons.cancelTip
                      }
                      disabled={update.isPending}
                      onClick={() =>
                        update.mutate({ id: x.id, cancelled: x.status !== "cancelled" })
                      }
                    />
                  )}
                  <IconAction
                    icon={Trash2}
                    variant="danger"
                    label={p.delete}
                    tip={ru.paymentIcons.deleteTip}
                    align="end"
                    disabled={remove.isPending}
                    onClick={async () =>
                      (await confirmed(p.deletePlannedConfirm(x.name))) && remove.mutate(x.id)
                    }
                  />
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <Missing action={p.addPlanned} onAction={() => setEditing("new")}>
          {p.emptyPlanned}
        </Missing>
      )}
      <FormError error={update.error || remove.error} />
      <YearlyPresets planned={planned} notify={notify} />
      <PlannedDialog
        value={editing}
        accounts={accounts}
        onClose={() => setEditing(null)}
        notify={notify}
      />
      <SettleDialog
        item={paying}
        accounts={accounts}
        today={today}
        onClose={() => setPaying(null)}
        notify={notify}
      />
    </Panel>
  );
}
