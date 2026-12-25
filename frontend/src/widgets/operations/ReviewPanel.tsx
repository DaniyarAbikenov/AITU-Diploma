import { useEffect, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { Transaction } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { groupByMerchant, hintText, reviewReasonText } from "@/shared/lib/review";
import { moneyIn } from "@/shared/model/model";
import { DayButton } from "@/entities/day";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { useWrite } from "@/shared/ui/hooks";
import { Select } from "@/shared/ui/select";
import { leaving, useHoldSpace } from "@/shared/ui/useHoldSpace";
import { Loading } from "@/shared/ui/kit";

const t = ru.tools;

/** Operations whose category the categorizer was unsure about: fix one or make a merchant rule. */
export function ReviewPanel({
  notify,
  bare,
  month = "all",
  onAllMonths,
}: {
  notify: (m: string) => void;
  bare?: boolean;
  /** «2026-12» leaves only that month's operations; the rest are counted below with a way to them. */
  month?: string;
  onAllMonths?: () => void;
}) {
  const all = useQuery(q.transactions);
  const cats = useQuery(q.categories);
  const [grouped, setGrouped] = useState(true);
  const waiting = (all.data ?? []).filter((x) => x.needsReview && !x.voided);
  const rows = month === "all" ? waiting : waiting.filter((x) => x.date.startsWith(month));
  const elsewhere = waiting.length - rows.length;
  // after one operation is recategorized, a toast offers the same for the whole merchant; several changes in a row
  // stack up (one per merchant, the latest category wins), so they can be approved one by one or all at once
  const [offers, setOffers] = useState<Offer[]>([]);
  const nameOf = (id: string) => cats.data?.find((c) => c.id === id)?.name ?? id;
  const setOffer = (o: { merchant: string; c: string }) =>
    setOffers((list) => [
      ...list.filter((x) => x.merchant !== o.merchant),
      { ...o, at: Date.now() },
    ]);
  const drop = (merchants: string[]) =>
    setOffers((list) => list.filter((x) => !merchants.includes(x.merchant)));
  const { hold, style: holdStyle } = useHoldSpace();
  // the row (or its group) is about to leave the list: its height stays as space, so the screen does not jump
  const holdRow = (id: string) =>
    hold(leaving(document.querySelector(`[data-review-row="${CSS.escape(id)}"]`)));
  const one = useWrite(
    ({ id, c }: { id: string; c: string }) => api.recategorize(id, c),
    () => undefined,
  );
  // the shared registry's hint: accepting is the person's own choice, «Не то» hides it for this merchant
  const hint = useWrite(
    ({ id, accept }: { id: string; accept: boolean }) => api.answerHint(id, accept),
    () => undefined,
  );
  // one or several merchants, one after another: each is its own rule on the server
  const bulk = useWrite(
    async (list: Offer[]) => {
      for (const o of list) await api.bulkCategorize(o.merchant, o.c);
      return list.map((o) => o.merchant);
    },
    (done) => {
      drop(done);
      notify(ru.crud.saved);
    },
  );
  if (all.isPending) return bare ? <Loading rows={2} h={44} /> : null;
  const groups = groupByMerchant(rows);
  const row = (x: Transaction) => (
    <ReviewRow
      key={x.id}
      tx={x}
      cats={cats.data ?? []}
      busy={one.isPending || bulk.isPending || hint.isPending}
      onHint={(accept) => {
        holdRow(x.id);
        hint.mutate(
          { id: x.id, accept },
          {
            onSuccess: () =>
              accept && x.hint && setOffer({ merchant: x.merchant, c: x.hint.categoryId }),
          },
        );
      }}
      onOne={(c) => {
        holdRow(x.id);
        one.mutate({ id: x.id, c }, { onSuccess: () => setOffer({ merchant: x.merchant, c }) });
      }}
      onConfirm={() => {
        holdRow(x.id);
        one.mutate(
          { id: x.id, c: x.categoryId },
          { onSuccess: () => setOffer({ merchant: x.merchant, c: x.categoryId }) },
        );
      }}
    />
  );
  return (
    <Panel anchor="review" title={t.reviewTitle(rows.length)} bare={bare}>
      {rows.length === 0 ? (
        <p className="nav-small">{elsewhere ? ru.opsTools.monthReviewEmpty : t.reviewEmpty}</p>
      ) : (
        <>
          <div className="nv-switch" role="group" aria-label={t.reviewViewLabel}>
            <button type="button" aria-pressed={grouped} onClick={() => setGrouped(true)}>
              {t.reviewByMerchant}
            </button>
            <button type="button" aria-pressed={!grouped} onClick={() => setGrouped(false)}>
              {t.reviewByDate}
            </button>
          </div>
          <div className="nv-review-list" style={holdStyle}>
            {grouped ? (
              groups.map((g) => (
                <ReviewGroup
                  key={g.key}
                  name={g.name}
                  rows={g.rows}
                  only={groups.length === 1}
                  row={row}
                />
              ))
            ) : (
              <ReviewList rows={rows} row={row} />
            )}
          </div>
        </>
      )}
      {elsewhere > 0 && (
        <button type="button" className="nav-text-button" onClick={onAllMonths}>
          {ru.opsTools.otherMonths(elsewhere)}
        </button>
      )}
      <FormError error={one.error || bulk.error || hint.error} />
      {offers.length > 0 && (
        <ApplyAllToasts
          offers={offers}
          nameOf={nameOf}
          busy={bulk.isPending}
          onApply={(list) => {
            const names = new Set(list.map((o) => o.merchant));
            document
              .querySelectorAll("[data-review-merchant]")
              .forEach(
                (el) => names.has(el.getAttribute("data-review-merchant") ?? "") && hold(el),
              );
            bulk.mutate(list);
          }}
          onClose={(merchant) => drop([merchant])}
        />
      )}
    </Panel>
  );
}

/** Operations to check, twenty at a time. */
function ReviewList({ rows, row }: { rows: Transaction[]; row: (x: Transaction) => ReactNode }) {
  const [limit, setLimit] = useState(20);
  return (
    <>
      <div className="nav-live-list">{rows.slice(0, limit).map(row)}</div>
      {rows.length > limit && (
        <button className="nav-secondary" onClick={() => setLimit(limit + 20)}>
          {t.more(rows.length - limit)}
        </button>
      )}
    </>
  );
}

/** One payment name of the queue, folded: the headings alone show which payments are the most frequent. */
function ReviewGroup({
  name,
  rows,
  only,
  row,
}: {
  name: string;
  rows: Transaction[];
  /** The only payment left: nothing to compare, so it starts open. */
  only: boolean;
  row: (x: Transaction) => ReactNode;
}) {
  const [open, setOpen] = useState(only);
  return (
    <details
      className="nv-review-group"
      open={open}
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>
        {name} · {t.reviewGroupCount(rows.length)}
      </summary>
      {open && <ReviewList rows={rows} row={row} />}
    </details>
  );
}

const TOAST_MS = 5000;

type Offer = { merchant: string; c: string; at: number };

/**
 * Toasts «применить ко всем», one per merchant, newest at the bottom; each goes away after 5 s, every timer waits
 * while the pointer or focus is on the stack. The stack sticks to the bottom of the window it is in: a fixed toast
 * inside a dialog is placed by the dialog, not by the screen, and ended up out of sight under a long list.
 */
function ApplyAllToasts({
  offers,
  nameOf,
  busy,
  onApply,
  onClose,
}: {
  offers: Offer[];
  nameOf: (id: string) => string;
  busy: boolean;
  onApply: (list: Offer[]) => void;
  onClose: (merchant: string) => void;
}) {
  const [paused, setPaused] = useState(false);
  return (
    <div
      className="nv-toast-stack"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      {offers.length > 1 && (
        <div className="nav-toast nav-toast-action nv-toast-all">
          <span>{t.applyAllCount(offers.length)}</span>
          <button className="nav-toast-button" disabled={busy} onClick={() => onApply(offers)}>
            {t.applyAllEvery}
          </button>
        </div>
      )}
      {offers.map((o) => (
        <ApplyAllToast
          key={`${o.merchant}|${o.c}|${o.at}`}
          merchant={o.merchant}
          category={nameOf(o.c)}
          paused={paused}
          busy={busy}
          onApply={() => onApply([o])}
          onClose={() => onClose(o.merchant)}
        />
      ))}
    </div>
  );
}

function ApplyAllToast({
  merchant,
  category,
  paused,
  busy,
  onApply,
  onClose,
}: {
  merchant: string;
  category: string;
  paused: boolean;
  busy: boolean;
  onApply: () => void;
  onClose: () => void;
}) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    if (paused) return;
    const timer = setTimeout(() => close.current(), TOAST_MS);
    return () => clearTimeout(timer);
  }, [paused]);
  return (
    <div className="nav-toast nav-toast-action" role="status">
      <Check size={18} />
      <span className="nv-toast-text">
        <strong>{category}</strong> · {merchant}
      </span>
      <button
        className="nav-toast-button"
        disabled={busy}
        onClick={onApply}
        aria-label={t.applyAllLabel(category, merchant)}
      >
        {t.applyAll}
      </button>
      <button className="nav-toast-close" aria-label={t.toastClose} onClick={onClose}>
        <X size={16} />
      </button>
    </div>
  );
}

function ReviewRow({
  tx,
  cats,
  busy,
  onOne,
  onConfirm,
  onHint,
}: {
  tx: Transaction;
  cats: { id: string; name: string; hidden?: boolean }[];
  busy: boolean;
  onOne: (c: string) => void;
  onConfirm: () => void;
  onHint: (accept: boolean) => void;
}) {
  const [cat, setCat] = useState(tx.categoryId);
  const nameOf = (id: string) => cats.find((c) => c.id === id)?.name ?? id;
  const why = reviewReasonText(tx, nameOf);
  const hint = hintText(tx, nameOf);
  return (
    <div className="nav-live-row" data-review-row={tx.id} data-review-merchant={tx.merchant}>
      <div>
        <strong>{tx.merchant}</strong>
        <p className="nav-small">
          <DayButton date={tx.date} /> · {moneyIn(tx.amount, tx.currency)}
        </p>
        {why && <p className="nav-small">{why}</p>}
        {hint && (
          <p className="nav-hint-chip">
            <span className="nav-pill" title={hint.tip}>
              {hint.label}
            </span>
            <button
              className="nav-text-button"
              disabled={busy}
              aria-label={t.hintAcceptLabel(hint.name, tx.merchant)}
              onClick={() => onHint(true)}
            >
              <Check size={14} /> {t.hintAccept}
            </button>
            <button
              className="nav-text-button"
              disabled={busy}
              title={t.hintDismissTip}
              onClick={() => onHint(false)}
            >
              <X size={14} /> {t.hintDismiss}
            </button>
          </p>
        )}
      </div>
      <label className="nav-field">
        {ru.crud.tx.category}
        <Select
          value={cat}
          aria-label={`${ru.crud.tx.category}: ${tx.merchant}`}
          onChange={(e) => {
            setCat(e.target.value);
            onOne(e.target.value);
          }}
          disabled={busy}
        >
          {cats
            .filter((c) => !c.hidden || c.id === tx.categoryId)
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
        </Select>
      </label>
      <button
        className="nav-secondary"
        title={t.reviewConfirmTip}
        disabled={busy}
        onClick={onConfirm}
      >
        <Check size={16} /> {t.reviewConfirm}
      </button>
    </div>
  );
}
