import { useEffect, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, Trash2, X } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { Transaction } from "@/shared/api/types";
import { Chart, baseAxis } from "@/shared/ui/charts";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import {
  coverageNotes,
  coverageRows,
  type CoverageKind,
  type CoverageRow,
} from "@/shared/lib/coverage";
import { compareMonths } from "@/shared/lib/month-compare";
import { groupByMerchant, hintText, reviewReasonText } from "@/shared/lib/review";
import { compact, money, moneyIn } from "@/shared/model/model";
import { DayButton } from "@/entities/day/DayButton";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { Select } from "@/shared/ui/select";
import { leaving, useHoldSpace } from "@/shared/ui/useHoldSpace";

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
  if (all.isPending) return bare ? <p className="nav-small">{ru.common.loading}</p> : null;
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

/** Which days the statements cover (DP-23): a chart with one row per account along the days, the warnings under it. */
export function CoveragePanel({ today }: { today: string }) {
  const c = useQuery(q.coverage);
  if (!c.data?.accounts.length) return null;
  const notes = coverageNotes(c.data, formatDay);
  const warnings = notes.filter((n) => n.warn);
  const rows = coverageRows(c.data, today);
  const chart = (
    <CoverageChart rows={rows} today={today} label={notes.map((n) => n.text).join(" ")} />
  );
  return (
    <Panel anchor="coverage" title={ru.coverage.title} className="nv-coverage">
      {warnings.length ? (
        <>
          {chart}
          <div className="nav-live-list">
            {warnings.map((n) => (
              <p key={n.text} className="nav-small nav-danger">
                {n.text}
              </p>
            ))}
          </div>
          <p className="nav-small">{ru.coverage.hint}</p>
        </>
      ) : (
        // nothing to fix: one line, the chart on demand
        <details>
          <summary>{ru.coverage.allGood}</summary>
          {chart}
        </details>
      )}
    </Panel>
  );
}

const COVERAGE_KINDS: CoverageKind[] = ["covered", "gap", "quiet", "after"];
const at = (iso: string) => Date.parse(`${iso}T00:00:00`);

function CoverageChart({
  rows,
  today,
  label,
}: {
  rows: CoverageRow[];
  today: string;
  label: string;
}) {
  const names = rows.map((r) => r.name);
  const first = Math.min(...rows.flatMap((r) => r.segments.map((s) => at(s.start))));
  const color = (p: Record<string, string>, k: CoverageKind) =>
    k === "covered" ? p.primary : k === "gap" ? p.risk : k === "quiet" ? p.warn : p.border;
  return (
    <Chart
      label={`${ru.coverage.chartLabel(rows.length)}. ${label}`}
      height={64 + rows.length * 40}
      option={(p) => ({
        ...baseAxis(p),
        grid: { left: 8, right: 32, top: 22, bottom: 40, containLabel: true },
        tooltip: {
          ...baseAxis(p).tooltip,
          trigger: "item",
          confine: true,
          formatter: (x: { value: [number, number, number, string, string, number] }) =>
            `${names[x.value[0]]}<br/>${ru.coverage.span(
              ru.coverage.legend[x.value[3] as CoverageKind],
              formatDay(x.value[4].slice(0, 10)),
              formatDay(x.value[4].slice(11)),
              x.value[5],
            )}`,
        },
        legend: {
          bottom: 0,
          left: 0,
          itemWidth: 12,
          itemHeight: 12,
          textStyle: { color: p["muted-foreground"], fontFamily: "Onest", fontSize: 12 },
          data: COVERAGE_KINDS.filter((k) =>
            rows.some((r) => r.segments.some((s) => s.kind === k)),
          ).map((k) => ru.coverage.legend[k]),
        },
        xAxis: {
          type: "time",
          min: first,
          max: at(today) + 86_400_000,
          splitNumber: 4,
          axisLabel: {
            hideOverlap: true,
            fontSize: 11,
            formatter: (v: number) =>
              new Date(v).toLocaleDateString("ru-RU", { month: "short" }).replace(".", ""),
          },
          splitLine: { show: true, lineStyle: { color: p.border, opacity: 0.6 } },
        },
        yAxis: {
          type: "category",
          data: names,
          inverse: true,
          axisTick: { show: false },
          axisLine: { show: false },
          axisLabel: { width: 112, overflow: "truncate", fontSize: 12, color: p.foreground },
        },
        series: COVERAGE_KINDS.map((k) => ({
          type: "custom",
          name: ru.coverage.legend[k],
          itemStyle: { color: color(p, k) },
          encode: { x: [1, 2], y: 0 },
          renderItem: (
            _: unknown,
            api: {
              value: (i: number) => number;
              coord: (v: [number, number]) => [number, number];
              size: (v: [number, number]) => [number, number];
              style: () => object;
            },
          ) => {
            const row = api.value(0);
            const a = api.coord([api.value(1), row]),
              b = api.coord([api.value(2), row]);
            const h = Math.min(18, api.size([0, 1])[1] * 0.55);
            return {
              type: "rect",
              shape: { x: a[0], y: a[1] - h / 2, width: Math.max(2, b[0] - a[0]), height: h, r: 3 },
              style: api.style(),
            };
          },
          data: rows.flatMap((r, i) =>
            r.segments
              .filter((s) => s.kind === k)
              .map((s) => [
                i,
                at(s.start),
                at(s.end) + 86_400_000,
                k,
                `${s.start}/${s.end}`,
                s.days,
              ]),
          ),
          markLine:
            k === "covered"
              ? {
                  silent: true,
                  symbol: "none",
                  label: {
                    // the category axis is inverted: the start of the line is the top of the plot
                    position: "start",
                    formatter: ru.coverage.today,
                    fontSize: 11,
                    color: p["muted-foreground"],
                  },
                  lineStyle: { color: p.foreground, type: "dashed", width: 1 },
                  data: [{ xAxis: at(today) }],
                }
              : undefined,
        })),
      })}
    />
  );
}

export function RulesPanel({ notify, bare }: { notify: (m: string) => void; bare?: boolean }) {
  const rules = useQuery(q.rules);
  const cats = useQuery(q.categories);
  const del = useWrite(
    (id: string) => api.deleteRule(id),
    () => notify(ru.crud.deleted),
  );
  const name = (id: string) => cats.data?.find((c) => c.id === id)?.name ?? id;
  return (
    <Panel anchor="rules" title={t.rulesTitle} bare={bare}>
      {rules.isPending ? (
        <p className="nav-small">{ru.common.loading}</p>
      ) : !rules.data?.length ? (
        <Missing>{t.rulesEmpty}</Missing>
      ) : (
        <div className="nav-live-list">
          {rules.data.map((r) => (
            <div className="nav-live-row" key={r.id}>
              <div>
                <strong>{r.merchant}</strong>
                <p className="nav-small">
                  → {name(r.categoryId)}
                  {r.kind ? ` · ${ru.txKind[r.kind]}` : ""}
                </p>
              </div>
              <button
                className="nav-text-button"
                aria-label={`${t.ruleDelete}: ${r.merchant}`}
                disabled={del.isPending}
                onClick={async () =>
                  (await confirmed(t.ruleDeleteConfirm(r.merchant))) && del.mutate(r.id)
                }
              >
                <Trash2 size={16} /> {ru.common.delete}
              </button>
            </div>
          ))}
        </div>
      )}
      <FormError error={del.error} />
    </Panel>
  );
}

/**
 * Spending by category in a month against the previous one. With "all months" or an unknown month
 * the caller passes the latest month with data, or "" when there is none: no request is sent then.
 */
export function CompareMonths({ month }: { month: string }) {
  const valid = /^\d{4}-(0[1-9]|1[0-2])$/.test(month);
  const s = useQuery({ ...q.summary(month), enabled: valid });
  const cats = useQuery(q.categories);
  const name = (id: string) => cats.data?.find((c) => c.id === id)?.name ?? id;
  const rows = (s.data?.topCategories ?? []).filter((r) => r.amount > 0 || r.prev > 0);
  const cmp = compareMonths(rows);
  const signed = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "") + money(Math.abs(v));
  const change = (delta: number, pct: number | null) =>
    delta === 0
      ? t.compareSame
      : pct == null
        ? `${signed(delta)}, ${t.compareNew}`
        : `${signed(delta)}, ${pct > 0 ? "+" : ""}${pct} %`;
  if (!valid) return <Missing>{t.compareNoData}</Missing>;
  return (
    <>
      {s.isPending ? (
        <p className="nav-small">{ru.common.loading}</p>
      ) : s.isError ? (
        <p className="nav-error" role="alert">
          {s.error.message}
        </p>
      ) : !rows.length ? (
        <Missing>{t.compareEmpty}</Missing>
      ) : (
        <Chart
          paletteScope=".navigator"
          height={Math.max(240, rows.length * 34)}
          label={rows
            .map((r) => `${name(r.categoryId)} ${compact(r.amount)} против ${compact(r.prev)}`)
            .join("; ")}
          option={(p) => ({
            ...baseAxis(p),
            legend: {
              data: [t.prevMonth, t.thisMonth],
              top: 0,
              textStyle: { color: p["muted-foreground"] },
            },
            grid: { left: 14, right: 28, top: 30, bottom: 4, containLabel: true },
            xAxis: {
              type: "value",
              // on a phone five labels run into each other
              splitNumber: 3,
              axisLabel: { formatter: (v: number) => compact(v), hideOverlap: true },
            },
            yAxis: { type: "category", inverse: true, data: rows.map((r) => name(r.categoryId)) },
            series: [
              {
                name: t.prevMonth,
                type: "bar",
                data: rows.map((r) => r.prev),
                itemStyle: { color: p.border },
              },
              {
                name: t.thisMonth,
                type: "bar",
                data: rows.map((r) => r.amount),
                itemStyle: { color: p.primary },
              },
            ],
          })}
        />
      )}
      {!s.isPending && !s.isError && rows.length > 0 && (
        <>
          <p className="nav-small">{t.compareTotal(change(cmp.delta, cmp.pct))}</p>
          {cmp.changes.length > 0 && (
            <div className="nav-live-list" aria-label={t.compareChanges}>
              <p className="nav-small">{t.compareChanges}</p>
              {cmp.changes.slice(0, 3).map((r) => (
                <div className="nav-live-row" key={r.categoryId}>
                  <span>{name(r.categoryId)}</span>
                  <strong>{change(r.delta, r.pct)}</strong>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}

/** Ambiguous transfer pairs from statements: the user picks which incoming operation is the same transfer. */
export function TransferPairsPanel({ notify }: { notify: (m: string) => void }) {
  const cands = useQuery(q.transferCandidates);
  const all = useQuery({ ...q.transactions, enabled: !!cands.data?.length });
  const link = useWrite(
    ({ outId, inId }: { outId: string; inId: string }) => api.linkTransfer(outId, inId),
    () => notify(ru.crud.saved),
  );
  if (!cands.data?.length) return null;
  const byId = new Map((all.data ?? []).map((x) => [x.id, x]));
  const label = (id: string) => {
    const x = byId.get(id);
    return x ? `${x.date} · ${x.merchant} · ${moneyIn(Math.abs(x.amount), x.currency)}` : id;
  };
  return (
    <Panel title={ru.dep.pairsTitle}>
      <p className="nav-small">{ru.dep.pairsText}</p>
      <div className="nav-live-list">
        {cands.data.map((c) => (
          <form
            key={c.outId}
            className="nav-live-row"
            onSubmit={(e) => {
              e.preventDefault();
              link.mutate({
                outId: c.outId,
                inId: String(new FormData(e.currentTarget).get("in")),
              });
            }}
          >
            <div>
              <strong>{label(c.outId)}</strong>
            </div>
            <label className="nav-field">
              {ru.dep.transferTo}
              <Select name="in">
                {c.inIds.map((id) => (
                  <option key={id} value={id}>
                    {label(id)}
                  </option>
                ))}
              </Select>
            </label>
            <button className="nav-secondary" disabled={link.isPending}>
              {ru.dep.link}
            </button>
          </form>
        ))}
      </div>
      <FormError error={link.error} />
    </Panel>
  );
}
