import { useState } from "react";
import { Plus } from "lucide-react";
import { api } from "@/api/client";
import type { Obligation } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatMonth } from "@/lib/navigator-live";
import { enteredAmount, owedIn, todayIn } from "@/lib/safe-to-spend";
import { money } from "../model";
import { Panel } from "../shared";
import { FormError, ObligationDialog, Shell } from "./forms";
import { useWrite } from "./hooks";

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
  return <p className="nav-small">{t.upcoming(formatMonth(next.from), money(next.amount))}</p>;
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
            {t.newAmount}
            <input name="amount" type="number" min={1} step={1} required inputMode="numeric" />
          </label>
          <label className="nav-field">
            {t.from}
            <input
              name="from"
              type="month"
              required
              defaultValue={settled(o, month) ? shiftMonth(month, 1) : month}
            />
          </label>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <FormError error={save.error} />
        </form>
      )}
      {!!o.amountHistory?.length && (
        <div className="nav-live-list">
          <p className="nav-small">
            <strong>{t.history}</strong>
          </p>
          <p className="nav-small">{t.before(money(o.baseAmount ?? o.amount))}</p>
          {o.amountHistory.map((a) => (
            <p className="nav-small" key={a.from}>
              {t.since(formatMonth(a.from), money(a.amount))}{" "}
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
          <input
            name="last"
            type="month"
            required
            min={o.startsAt ?? undefined}
            defaultValue={o.endsAt ?? (settled(o, month) ? month : shiftMonth(month, -1))}
          />
        </label>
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
        <button type="button" className="nav-secondary" onClick={() => changes.amount(o.id)}>
          {t.amount}
        </button>
      )}
      {over ? (
        <button
          type="button"
          className="nav-text-button"
          disabled={changes.reopen.isPending}
          onClick={() => changes.reopen.mutate(o.id)}
        >
          {t.reopen}
        </button>
      ) : (
        <button type="button" className="nav-text-button" onClick={() => changes.close(o.id)}>
          {o.endsAt ? t.term : t.close}
        </button>
      )}
    </>
  );
}

/** The short way from the month plan: add a payment, change an amount, close one. */
export function ObligationsQuick({
  obligations,
  today,
  notify,
}: {
  obligations: Obligation[];
  today: string;
  notify: (m: string) => void;
}) {
  const [adding, setAdding] = useState(false);
  const changes = useObligationChanges(obligations, notify);
  const month = today.slice(0, 7);
  const rows = obligations.filter(
    (o) => o.confirmed && !o.rejected && (!o.endsAt || o.endsAt >= month),
  );
  return (
    <Panel title={t.quickTitle}>
      <p className="nav-small">{t.quickHint}</p>
      {rows.length ? (
        <div className="nav-live-list">
          {rows.map((o) => (
            <div className="nav-live-row" key={o.id}>
              <div>
                <strong>{o.name}</strong>
                <p className="nav-small">
                  {owedIn(o, month)
                    ? t.perMonth(money(o.rule?.amountThisMonth ?? enteredAmount(o, month)))
                    : t.startsFrom(formatMonth(o.startsAt!))}
                  {o.endsAt ? ` · ${t.until(formatMonth(o.endsAt))}` : ""}
                </p>
                <AmountChangeLine o={o} />
              </div>
              <div className="nav-actions">
                <CloseButtons o={o} changes={changes} />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="nav-small">{t.quickEmpty}</p>
      )}
      <button type="button" className="nav-primary" onClick={() => setAdding(true)}>
        <Plus size={16} /> {ru.crud.payments.add}
      </button>
      {changes.dialogs}
      <ObligationDialog
        key={adding ? "adding" : "idle"}
        value={adding ? "new" : null}
        onClose={() => setAdding(false)}
        notify={notify}
      />
    </Panel>
  );
}
