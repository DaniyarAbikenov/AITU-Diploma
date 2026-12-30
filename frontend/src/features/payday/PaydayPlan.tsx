import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { PaydayPlan, PaydayRow } from "@/shared/api/types";
import {
  Dialog,
  DialogActions,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { MoneyInput } from "@/shared/ui/money-input";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { ru } from "@/shared/i18n/ru";
import { formatMoney } from "@/shared/lib/format";
import { dayWords } from "@/shared/lib/notifications";
import { planTotals } from "@/shared/lib/savings-feed";
import { FormError } from "@/features/forms";
import { openAddress } from "@/shared/routing/url-state";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.nudges.plan;

/** «Распределить зарплату» in its own window: nothing is recorded without «Применить». */
export function PaydayPlanDialog({
  open,
  onClose,
  notify,
}: {
  open: boolean;
  onClose: () => void;
  notify?: (m: string) => void;
}) {
  const plan = useQuery({ ...q.paydayPlan, enabled: open });
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="navigator nav-dialog nav-payday" aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle>{ru.nudges.planTitle}</DialogTitle>
        </DialogHeader>
        {plan.data ? (
          <PlanBody
            key={plan.data.payout?.date}
            plan={plan.data}
            onClose={onClose}
            notify={notify}
          />
        ) : (
          <FormError error={plan.error} />
        )}
        {open && <FirstStep onOpen={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

/** «Начните с этого»: the current step of «С чего начать экономить», without its figure. */
function FirstStep({ onOpen }: { onOpen: () => void }) {
  const step = useQuery(q.savingsStart).data?.step;
  if (!step) return null;
  const s = ru.savingsStart;
  const title =
    step.kind === "place"
      ? s.placeTitle(step.name ?? "")
      : step.kind === "subs"
        ? s.subsTitle
        : step.kind === "group"
          ? s.groupTitle(step.name ?? "")
          : s.weeklyTitle;
  return (
    <p className="nav-small">
      {s.start}: {title}{" "}
      <button
        type="button"
        className="nav-text-button"
        onClick={() => {
          onOpen();
          openAddress("/navigator?tab=savings");
        }}
      >
        {s.openStep}
      </button>
    </p>
  );
}

type Row = Pick<PaydayRow, "key" | "type" | "id" | "name" | "mode"> &
  Partial<PaydayRow> & { typed: string };

/** Tenge of a row: a percent is of the payout, cut to a tiyn as the server does (services/salary_split). */
const amountOf = (r: Row, payout: number) => {
  const n = Number(r.typed) || 0;
  return r.mode === "percent" ? Math.floor(payout * n) / 100 : n;
};

/** This payout's split can still be changed: a plan applied before splits were kept cannot. */
const canEdit = (plan: PaydayPlan) =>
  (plan.status === "ready" && (!plan.applied || plan.split?.date === plan.payout?.date)) ||
  (plan.status === "gap" && !!plan.split && plan.split.date === plan.payout?.date);

function PlanBody({
  plan,
  onClose,
  notify,
}: {
  plan: PaydayPlan;
  onClose: () => void;
  notify?: ((m: string) => void) | undefined;
}) {
  const [rows, setRows] = useState<Row[]>(() =>
    plan.rows.map((r) => ({ ...r, typed: r.value ? String(r.value) : "" })),
  );
  const [keep, setKeep] = useState(plan.split?.keep ?? true);
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [sum, setSum] = useState("");
  const apply = useWrite(api.applyPaydayPlan, () => {
    notify?.(t.done);
    onClose();
  });
  if (!canEdit(plan) || !plan.payout) {
    if (plan.applied) return <p>{t.applied}</p>;
    if (plan.status === "no_needs") return <p>{t.needNeeds}</p>;
    if (plan.status === "gap") return <p>{t.gap(formatMoney(plan.shortfall ?? 0))}</p>;
    return <p>{t.noPlan}</p>;
  }
  const payout = plan.payout.amount;
  const totals = planTotals(
    plan,
    rows.map((r) => amountOf(r, payout)),
  );
  const left = (plan.canSave ?? 0) - totals.saved;
  const notYet = (plan.free ?? 0) - (plan.canSave ?? 0);
  const until = plan.until ? dayWords(plan.until) : "";
  const days = plan.days ?? 1;
  const patch = (key: string, p: Partial<Row>) =>
    setRows((all) => all.map((r) => (r.key === key ? { ...r, ...p } : r)));
  const flip = (r: Row) => {
    const now = amountOf(r, payout);
    if (r.mode === "percent")
      return patch(r.key, { mode: "fixed", typed: now ? String(Math.round(now)) : "" });
    const pct = payout > 0 ? Math.min(100, Math.round((now / payout) * 1000) / 10) : 0;
    patch(r.key, { mode: "percent", typed: pct ? String(pct) : "" });
  };
  const add = () => {
    if (!name.trim() || !(Number(sum) > 0)) return;
    setRows((all) => [
      ...all,
      {
        key: `new:${Date.now()}`,
        type: "own",
        id: null,
        name: name.trim(),
        mode: "fixed",
        typed: sum,
      },
    ]);
    setName("");
    setSum("");
    setAdding(false);
  };
  const hint = (r: Row) => {
    if (r.mode === "percent")
      return t.percentHint(r.typed || "0", formatMoney(amountOf(r, payout)));
    if (r.type === "own") return t.ownHint;
    if (r.type === "planned" && r.due)
      return t.heavyHint(formatMoney(r.total ?? 0), dayWords(r.due), r.payouts ?? 1);
    if (r.type === "goal") return t.goalHint(formatMoney(r.saved ?? 0), formatMoney(r.total ?? 0));
    return null;
  };
  const line = (r: Row) => (
    <div key={r.key} className="nav-split-row">
      <div>
        <span>{r.name}</span>
        {hint(r) && <small>{hint(r)}</small>}
      </div>
      <MoneyInput
        min={0}
        max={r.mode === "percent" ? 100 : undefined}
        aria-label={r.mode === "percent" ? t.percentOf(r.name) : t.sumOf(r.name)}
        value={r.typed}
        onValueChange={(v) => patch(r.key, { typed: v })}
      />
      <button
        type="button"
        className="nav-split-unit"
        aria-label={r.mode === "percent" ? t.toSum(r.name) : t.toPercent(r.name)}
        onClick={() => flip(r)}
      >
        {r.mode === "percent" ? "%" : "₸"}
      </button>
      {r.type === "own" ? (
        <button
          type="button"
          className="nav-split-remove"
          aria-label={t.remove(r.name)}
          onClick={() => setRows((all) => all.filter((x) => x.key !== r.key))}
        >
          <X size={18} aria-hidden="true" />
        </button>
      ) : (
        <span />
      )}
    </div>
  );
  const group = (title: string, types: Row["type"][], after?: ReactNode) => {
    const own = rows.filter((r) => types.includes(r.type));
    return (
      (own.length > 0 || after) && (
        <section className="nav-split-group">
          <h3>{title}</h3>
          {own.map(line)}
          {after}
        </section>
      )
    );
  };
  const row = (label: string, value: number, minus = false) => (
    <div>
      <dt>{label}</dt>
      <dd>
        {minus && value > 0 && "−"}
        {formatMoney(value)}
      </dd>
    </div>
  );
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        apply.mutate({
          lines: rows
            .filter((r) => amountOf(r, payout) > 0)
            .map((r) => ({
              type: r.type,
              ...(r.type === "own" ? { name: r.name } : r.id ? { id: Number(r.id) } : {}),
              ...(r.mode === "percent"
                ? { percent: Number(r.typed) }
                : { amount: Number(r.typed) }),
            })),
          suggested: plan.rows.reduce((a, r) => a + r.amount, 0),
          keep,
        });
      }}
    >
      <dl className="nav-payday-rows">
        {row(t.received(dayWords(plan.payout.date)), payout)}
        {row(t.available, plan.available ?? 0)}
        {!!plan.coming && row(t.coming(until), plan.coming)}
        {row(t.mandatory(until), plan.mandatory ?? 0, true)}
        {row(
          t.needs(days, formatMoney(Math.round((plan.needs ?? 0) / days))),
          plan.needs ?? 0,
          true,
        )}
        {row(t.cushion, plan.cushion ?? 0, true)}
        {notYet > 0 && row(t.notYet, notYet, true)}
      </dl>
      <div className="nav-split-left" role="status">
        <span>{left < 0 ? t.short : t.left}</span>
        <strong>{formatMoney(Math.abs(left))}</strong>
      </div>
      {group(t.goals, ["reserve", "goal"])}
      {group(t.heavy, ["planned"])}
      {group(
        t.own,
        ["own"],
        adding ? (
          <div
            className="nav-split-new"
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              e.preventDefault(); // Enter adds the item, it does not apply the whole window
              add();
            }}
          >
            <label className="nav-field">
              {t.newName}
              <input
                maxLength={80}
                autoFocus
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <label className="nav-field">
              {t.newSum}
              <MoneyInput min={0} value={sum} onValueChange={setSum} />
            </label>
            <button type="button" className="nav-secondary" onClick={add}>
              {t.add}
            </button>
          </div>
        ) : (
          <button type="button" className="nav-secondary" onClick={() => setAdding(true)}>
            {t.addOwn}
          </button>
        ),
      )}
      <label className="nav-checkbox">
        <input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} />
        {t.keep}
      </label>
      <dl className="nav-payday-rows">
        {row(t.saved, totals.saved)}
        {row(t.living(until), Math.max(0, totals.living))}
        {totals.perDayLater === undefined && row(t.perDay, totals.perDay)}
      </dl>
      {totals.perDayLater !== undefined && (
        <p className="nav-small">
          {t.perDayStaged(
            dayWords(totals.perDayUntil!),
            formatMoney(totals.perDay),
            formatMoney(totals.perDayLater),
          )}
        </p>
      )}
      {left < 0 && (
        <p className="nav-error" role="alert">
          {t.tooMuch}
        </p>
      )}
      <FormError error={apply.error} />
      <DialogActions>
        <button
          className="nav-primary"
          disabled={apply.isPending || left < 0 || (totals.saved <= 0 && !plan.split)}
        >
          {t.apply}
        </button>
      </DialogActions>
    </form>
  );
}

/** «Пришла зарплата»: on the overview and in the month's plan while the payout is not split yet. */
export function PaydayCard({ notify }: { notify?: ((m: string) => void) | undefined }) {
  const plan = useQuery(q.paydayPlan).data;
  const [open, setOpen] = useState(false);
  const show = plan?.status === "ready" && !plan.applied && plan.payout;
  return (
    <>
      {show && (
        <Panel title={t.came(formatMoney(plan.payout!.amount))} anchor="salary">
          <p className="nav-small">
            {t.freeAfter(plan.until ? dayWords(plan.until) : "", formatMoney(plan.free ?? 0))}
          </p>
          <button type="button" className="nav-primary" onClick={() => setOpen(true)}>
            {ru.nudges.planButton}
          </button>
        </Panel>
      )}
      <PaydayPlanDialog open={open} onClose={() => setOpen(false)} {...(notify && { notify })} />
    </>
  );
}

/** The month's plan: the salary as it was split, or the way to split it. */
export function SalarySplitPanel({
  notify,
  onNeeds,
}: {
  notify?: ((m: string) => void) | undefined;
  onNeeds: () => void;
}) {
  const plan = useQuery(q.paydayPlan).data;
  const [open, setOpen] = useState(false);
  const done = useWrite(api.paydayItemDone, () => notify?.(ru.crud.saved));
  if (!plan) return null;
  const split = plan.split;
  if (!split)
    return plan.status === "no_needs" ? (
      <Panel title={ru.nudges.planTitle}>
        <Missing action={ru.plan.addNeeds} onAction={onNeeds}>
          {t.needNeeds}
        </Missing>
      </Panel>
    ) : (
      <PaydayCard notify={notify} />
    );
  const next = split.date !== plan.payout?.date && plan.status === "ready" && !plan.applied;
  return (
    <>
      {next && <PaydayCard notify={notify} />}
      <Panel title={t.splitTitle}>
        <dl className="nav-payday-rows">
          {split.items.map((x) => (
            <div key={x.key}>
              <dt>
                {x.name}
                {x.held && (
                  <button
                    type="button"
                    className="nav-text-button"
                    aria-label={`${t.itemDone}: ${x.name}`}
                    disabled={done.isPending}
                    onClick={() => done.mutate(x.key)}
                  >
                    {t.itemDone}
                  </button>
                )}
                {x.done && <span className="nav-pill ok">{t.itemIsDone}</span>}
              </dt>
              <dd>{formatMoney(x.amount)}</dd>
            </div>
          ))}
          <div className="nav-split-total">
            <dt>{t.total}</dt>
            <dd>{formatMoney(split.total)}</dd>
          </div>
        </dl>
        {split.items.some((x) => x.held) && (
          <p className="nav-small">{t.heldNote(dayWords(split.until))}</p>
        )}
        <FormError error={done.error} />
        {canEdit(plan) && !next && (
          <button type="button" className="nav-secondary" onClick={() => setOpen(true)}>
            {t.change}
          </button>
        )}
      </Panel>
      <PaydayPlanDialog open={open} onClose={() => setOpen(false)} {...(notify && { notify })} />
    </>
  );
}
