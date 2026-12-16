import { useState } from "react";
import { amountLabel } from "@/lib/plan-currency";
import { DialogActions } from "@/components/ui/dialog";
import { Banknote, CalendarClock, Plus, RotateCcw } from "lucide-react";
import { api } from "@/api/client";
import type { Obligation } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatMonth } from "@/lib/navigator-live";
import { enteredAmount, owedIn, todayIn } from "@/lib/safe-to-spend";
import { moneyIn } from "../model";
import { Panel } from "../shared";
import { FormError, ObligationDialog, Shell } from "./forms";
import { useWrite } from "./hooks";
import { IconAction } from "./IconAction";
import { MoneyInput } from "@/components/ui/money-input";
import { MonthInput } from "@/components/ui/date-input";

const t = ru.obChange;

function shiftMonth(month: string, by: number) {
  const i = +month.slice(0, 4) * 12 + +month.slice(5, 7) - 1 + by;
  return `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
}
const thisMonth = () => todayIn().slice(0, 7);
/** Nothing is left to pay this month: a change or the end most likely starts after it. */
const settled = (o: Obligation, month: string) =>
  !!o.markedPaid?.includes(month) || o.leftByMonth?.[month] === 0;

/** "From December it will be 27 000": a change that is already entered but has not started. */
export function AmountChangeLine({ o }: { o: Obligation }) {
  const next = o.amountHistory?.find((a) => a.from > thisMonth());
  if (!next || o.rule) return null;
  return (
    <p className="nav-small">
      {t.upcoming(formatMonth(next.from), moneyIn(next.amount, o.currency))}
    </p>
  );
}

function AmountDialog({
  o,
  onClose,
  notify,
}: {
  o: Obligation;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const month = thisMonth();
  const save = useWrite(
    (v: { month: string; amount: number }) => api.setObligationAmount(o.id, v.month, v.amount),
    () => {
      onClose();
      notify(ru.crud.saved);
    },
  );
  const undo = useWrite(
    (m: string) => api.deleteObligationAmount(o.id, m),
    () => notify(ru.crud.saved),
  );
  return (
    <Shell open title={t.amountTitle(o.name)} hint={t.amountHint} onClose={onClose}>
      {o.rule ? (
        <p className="nav-warning">{t.byRule}</p>
      ) : (
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            save.mutate({ month: String(f.get("from")), amount: Number(f.get("amount")) });
          }}
        >
          <label className="nav-field">
            {amountLabel(t.newAmount, o.currency)}
            <MoneyInput
              name="amount"
              min={1}
              step={o.currency && o.currency !== "KZT" ? "any" : 1}
              required
              inputMode="decimal"
            />
          </label>
          <label className="nav-field">
            {t.from}
            <MonthInput
              name="from"
              required
              defaultValue={settled(o, month) ? shiftMonth(month, 1) : month}
            />
          </label>
          <DialogActions>
            <button className="nav-primary" disabled={save.isPending}>
              {ru.common.save}
            </button>
            <FormError error={save.error} />
          </DialogActions>
        </form>
      )}
      {!!o.amountHistory?.length && (
        <div className="nav-live-list">
          <p className="nav-small">
            <strong>{t.history}</strong>
          </p>
          <p className="nav-small">{t.before(moneyIn(o.baseAmount ?? o.amount, o.currency))}</p>
          {o.amountHistory.map((a) => (
            <p className="nav-small" key={a.from}>
              {t.since(formatMonth(a.from), moneyIn(a.amount, o.currency))}{" "}
              <button
                type="button"
                className="nav-text-button"
                disabled={undo.isPending}
                onClick={() => undo.mutate(a.from)}
              >
                {t.undo}
              </button>
            </p>
          ))}
          <FormError error={undo.error} />
        </div>
      )}
    </Shell>
  );
}

function CloseDialog({
  o,
  onClose,
  notify,
}: {
  o: Obligation;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const month = thisMonth();
  const save = useWrite(
    (endsAt: string | null) => api.updateObligation(o.id, { endsAt }),
    (saved) => {
      onClose();
      notify(saved.endsAt ? t.closed : t.reopened);
    },
  );
  return (
    <Shell open title={t.closeTitle(o.name)} hint={t.closeHint} onClose={onClose}>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(String(new FormData(e.currentTarget).get("last")));
        }}
      >
        <label className="nav-field">
          {t.lastMonth}
          <MonthInput
            name="last"
            required
            min={o.startsAt ?? undefined}
            defaultValue={o.endsAt ?? (settled(o, month) ? month : shiftMonth(month, -1))}
          />
        </label>
        <DialogActions>
          <button className="nav-primary" disabled={save.isPending}>
            {t.closeSave}
          </button>
          {o.endsAt && (
            <button
              type="button"
              className="nav-secondary"
              disabled={save.isPending}
              onClick={() => save.mutate(null)}
            >
              {t.noEnd}
            </button>
          )}
          <FormError error={save.error} />
        </DialogActions>
      </form>
    </Shell>
  );
}

/** Dialogs "new amount" and "close", shared by the full list and the short one. */
export function useObligationChanges(obligations: Obligation[], notify: (m: string) => void) {
  const [open, setOpen] = useState<{ id: string; what: "amount" | "close" } | null>(null);
  const reopen = useWrite(
    (id: string) => api.updateObligation(id, { endsAt: null }),
    () => notify(t.reopened),
  );
  const o = obligations.find((x) => x.id === open?.id);
  const close = () => setOpen(null);
  return {
    amount: (id: string) => setOpen({ id, what: "amount" }),
    close: (id: string) => setOpen({ id, what: "close" }),
    reopen,
    dialogs: (
      <>
        {o && open?.what === "amount" && <AmountDialog o={o} onClose={close} notify={notify} />}
        {o && open?.what === "close" && <CloseDialog o={o} onClose={close} notify={notify} />}
        <FormError error={reopen.error} />
      </>
    ),
  };
}

export function CloseButtons({
  o,
  changes,
}: {
  o: Obligation;
  changes: ReturnType<typeof useObligationChanges>;
}) {
  if (o.rejected || !o.confirmed) return null;
  const over = !!o.endsAt && o.endsAt < thisMonth();
  return (
    <>
      {!over && (
        <IconAction
          icon={Banknote}
          label={t.amount}
          tip={ru.paymentIcons.amountTip}
          onClick={() => changes.amount(o.id)}
        />
      )}
      {over ? (
        <IconAction
          icon={RotateCcw}
          label={t.reopen}
          tip={ru.paymentIcons.reopenTip}
          disabled={changes.reopen.isPending}
          onClick={() => changes.reopen.mutate(o.id)}
        />
      ) : (
        <IconAction
          icon={CalendarClock}
          label={o.endsAt ? t.term : t.close}
          tip={o.endsAt ? ru.paymentIcons.termTip : ru.paymentIcons.closeTip}
          onClick={() => changes.close(o.id)}
        />
      )}
    </>
  );
}
