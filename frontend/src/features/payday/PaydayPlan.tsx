import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { PaydayPlan, PaydayVariantName } from "@/shared/api/types";
import {
  Dialog,
  DialogActions,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { MoneyInput } from "@/shared/ui/money-input";
import { ru } from "@/shared/i18n/ru";
import { formatMoney } from "@/shared/lib/format";
import { dayWords } from "@/shared/lib/notifications";
import { planTotals } from "@/shared/lib/savings-feed";
import { FormError } from "@/features/forms";
import { openAddress } from "@/shared/routing/url-state";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.nudges.plan;
const NAMES: PaydayVariantName[] = ["careful", "usual", "active"];

/** «План на зарплату» in its own window: nothing is recorded without «Применить план». */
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
          <PlanBody plan={plan.data} onClose={onClose} notify={notify} />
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

function PlanBody({
  plan,
  onClose,
  notify,
}: {
  plan: PaydayPlan;
  onClose: () => void;
  notify?: ((m: string) => void) | undefined;
}) {
  const [name, setName] = useState<PaydayVariantName>("usual");
  const [typed, setTyped] = useState<Record<string, string>>({});
  const apply = useWrite(api.applyPaydayPlan, () => {
    notify?.(t.done);
    onClose();
  });
  if (plan.applied) return <p>{t.applied}</p>;
  if (plan.status === "no_needs") return <p>{t.needNeeds}</p>;
  if (plan.status === "gap") return <p>{t.gap(formatMoney(plan.shortfall ?? 0))}</p>;
  const variant = plan.variants[name];
  if (plan.status !== "ready" || !variant || !plan.payout) return <p>{t.noPlan}</p>;

  const lines = [
    ...plan.heavy.map((h) => ({
      key: `p${h.plannedId}`,
      type: "planned" as const,
      id: Number(h.plannedId),
      label: t.heavyHint(h.name, dayWords(h.due), h.payouts),
      suggested: h.amount,
    })),
    ...variant.goals.map((g) => ({
      key: `g${g.goalId}`,
      type: "goal" as const,
      id: Number(g.goalId),
      label: g.name,
      suggested: g.amount,
    })),
  ];
  const amounts = lines.map((l) => Number(typed[l.key] ?? l.suggested) || 0);
  const totals = planTotals(plan, amounts);
  // there is free money in the period, but it has not come yet
  const waits = plan.stages.length > 1 && (plan.free ?? 0) > 0 && variant.saved === 0;
  const until = plan.until ? dayWords(plan.until) : "";
  const share = plan.share;
  const group = (type: "planned" | "goal", title: string) =>
    lines.some((l) => l.type === type) && (
      <>
        <h3>{title}</h3>
        {lines
          .filter((l) => l.type === type)
          .map((l) => (
            <label key={l.key} className="nav-field">
              {l.label}
              <MoneyInput
                min={0}
                value={typed[l.key] ?? l.suggested}
                onValueChange={(v) => setTyped({ ...typed, [l.key]: v })}
              />
            </label>
          ))}
      </>
    );
  const row = (label: string, value: number) => (
    <div>
      <dt>{label}</dt>
      <dd>{formatMoney(value)}</dd>
    </div>
  );
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        apply.mutate({
          lines: lines
            .map((l, i) => ({ type: l.type, id: l.id, amount: amounts[i]! }))
            .filter((l) => l.amount > 0),
          suggested: lines.reduce((a, l) => a + l.suggested, 0),
        });
      }}
    >
      <dl className="nav-payday-rows">
        {row(t.received(dayWords(plan.payout.date)), plan.payout.amount)}
        {row(t.available, plan.available ?? 0)}
        {!!plan.coming && row(t.coming(until), plan.coming)}
        {row(t.mandatory(until), plan.mandatory ?? 0)}
        {row(t.needs, plan.needs ?? 0)}
        {row(t.cushion, plan.cushion ?? 0)}
        {row(t.free, plan.free ?? 0)}
      </dl>
      <div className="nv-switch" role="group" aria-label={t.variants}>
        {NAMES.map((n) => (
          <button
            key={n}
            type="button"
            aria-pressed={n === name}
            onClick={() => {
              setName(n);
              setTyped({});
            }}
          >
            {t.names[n]}
          </button>
        ))}
      </div>
      <p className="nav-small">
        {t.share(variant.sharePct)}
        {share && `. ${t.reason[share.reason](share.periods)}`}
      </p>
      {group("planned", t.heavy)}
      {group("goal", t.goals)}
      {waits ? (
        <p className="nav-small">{t.waits(dayWords(plan.stages[0]!.until))}</p>
      ) : (
        lines.length === 0 && <p className="nav-small">{t.nothing}</p>
      )}
      <dl className="nav-payday-rows">
        {row(t.saved, totals.saved)}
        {row(t.living(until), totals.living)}
      </dl>
      <p className="nav-small">
        {totals.perDayLater === undefined
          ? t.perDay(formatMoney(totals.perDay))
          : t.perDayStaged(
              dayWords(totals.perDayUntil!),
              formatMoney(totals.perDay),
              formatMoney(totals.perDayLater),
            )}
      </p>
      {totals.tooMuch && <p className="nav-error">{t.tooMuch}</p>}
      <FormError error={apply.error} />
      <DialogActions>
        <button
          className="nav-primary"
          disabled={apply.isPending || totals.tooMuch || totals.saved <= 0}
        >
          {t.apply}
        </button>
      </DialogActions>
    </form>
  );
}

/** The button next to the limit: only while a payout has come and its plan is not applied. */
export function PaydayPlanButton({ notify }: { notify: (m: string) => void }) {
  const plan = useQuery(q.paydayPlan);
  const [open, setOpen] = useState(false);
  const show = plan.data?.status === "ready" && !plan.data.applied;
  return (
    <>
      {show && (
        <button type="button" className="nav-secondary" onClick={() => setOpen(true)}>
          {ru.nudges.planButton}
        </button>
      )}
      <PaydayPlanDialog open={open} onClose={() => setOpen(false)} notify={notify} />
    </>
  );
}
