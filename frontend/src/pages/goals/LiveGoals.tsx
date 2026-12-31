import { accountAnchor } from "@/shared/lib/nav-target";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { askConfirm } from "@/shared/ui/confirm-dialog";
import { formatDate } from "@/shared/lib/format";
import { formatMonth } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { NumberRef } from "@/entities/explain";
import { GoalsScreen } from "@/widgets/goals";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { ContributeDialog, ContributionHistory } from "@/features/goal";
import { GoalLinkForm } from "@/features/goal";
import { GoalForm, GoalWhyForm } from "@/features/goal";
import {
  DreamActions,
  DreamForm,
  DreamStages,
  dreamNote,
  dreamTotals,
  useDreams,
} from "@/features/dream";
import type { LiveGoal, LiveProps } from "@/shared/model/types";

const t = ru.live.goals;

/** Goals from /api/v1/goals only: amounts and dates come from the user. */
export function LiveGoals({ goals, accounts, today, notify, go, snap }: LiveProps) {
  const onGoalAccounts = snap.onGoalAccounts;
  const qc = useQueryClient();
  const [formOpen, setFormOpen] = useState(false),
    [investing, setInvesting] = useState<string | null>(null),
    [taking, setTaking] = useState<string | null>(null),
    [linking, setLinking] = useState<string | null>(null),
    [whyOf, setWhyOf] = useState<string | null>(null),
    [dreamFormOpen, setDreamFormOpen] = useState(false);
  /** A goal with stages (a dream) is one row; its stages are listed inside it and not a second time as goals. */
  const { items: dreams, stageIds } = useDreams();
  const plainGoals = goals.filter((g) => !stageIds.has(g.id));
  const freeGoals = plainGoals.filter((g) => !g.plannedId);
  const remove = useMutation({
    mutationFn: api.deleteGoal,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["goals"] }),
  });
  const unlink = useMutation({
    mutationFn: (id: string) => api.updateGoal(id, { accountId: null }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["goals"] });
      notify(t.unlinked);
    },
    onError: (e: Error) => notify(e.message),
  });
  /** A sinking fund («копилка») of a yearly payment: deleted with the payment, not here. */
  const deleteButton = (g: LiveGoal) =>
    g.plannedId ? null : (
      <button
        className="nav-text-button"
        onClick={async () => {
          if (await askConfirm(t.deleteConfirm(g.name))) remove.mutate(g.id);
        }}
      >
        <Trash2 size={14} /> {ru.common.delete}
      </button>
    );
  /** The fund's month: what to put aside now, from the server (services/sinking.py). */
  const fundLine = (g: LiveGoal) => {
    const f = g.fund;
    if (!f) return null;
    const text =
      f.status === "funded"
        ? ru.sinking.funded
        : f.status === "overdue"
          ? ru.sinking.overdue
          : f.status === "last_month"
            ? ru.sinking.lastMonth(money(f.contribution))
            : ru.sinking.fundLine(money(f.contribution), formatDate(f.due, true));
    return (
      <>
        <span className="nav-pill">{ru.sinking.badge}</span> {text}
      </>
    );
  };
  /** «До цели N; при нынешнем темпе — к X; чтобы успеть к Y — Z в месяц»: every number is a field of the server's
   * projection (services/goals.outlook, SoT-013); the screen computes none of them. */
  const outlookLine = (g: LiveGoal) => {
    const p = g.projection;
    if (p.reached) return <>{t.reachedLine}</>;
    if (p.etaMonth == null && p.pace !== "actual" && !(p.paceMonthly ?? 0))
      return <Missing>{t.noPace}</Missing>;
    const pace =
      p.pace === "actual"
        ? t.paceActual(money(p.paceMonthly ?? 0), p.actualMonths ?? 0)
        : t.pacePlanned(money(p.paceMonthly ?? 0));
    return (
      <>
        {t.leftTo(money(p.left ?? 0))};{" "}
        {p.etaMonth ? t.atPace(pace, formatMonth(p.etaMonth)) : t.noDate};{" "}
        {t.toDeadline(formatMonth(g.deadline))}
        <NumberRef id="goal_required" refId={g.id}>
          {money(p.requiredMonthly)}
        </NumberRef>
        {t.perMonth}
      </>
    );
  };
  const whyButton = (g: LiveGoal) => (
    <button className="nav-text-button" onClick={() => setWhyOf(g.id)}>
      {g.why ? t.whyEdit : t.whyAdd}
    </button>
  );
  /** A goal linked to an account: saved is that account's balance, so no "Вложить" and no contribution history. */
  const linkedLines = (g: LiveGoal) => [
    <>
      {t.fromAccount(g.accountName ?? "")}
      {g.accountBalanceAsOf ? ` · ${t.balanceAsOf(formatDate(g.accountBalanceAsOf, true))}` : ""}
    </>,
    ...(g.accountBalanceAsOf ? [] : [<Missing>{t.balanceUnknown}</Missing>]),
    t.linkedTakeHint,
    outlookLine(g),
    g.monthly > 0
      ? t.inflowThisMonthOf(money(g.savedThisMonth ?? 0), money(g.monthly))
      : t.inflowThisMonth(money(g.savedThisMonth ?? 0)),
  ];
  /** Store promotions on the goal's subject, with the last day and the store's page; nothing when there are none. */
  const promoBlock = (g: LiveGoal): React.ReactNode =>
    g.promos?.length ? (
      <div className="nav-promos nv-hint">
        <div className="nav-promos-title">{t.promosTitle}</div>
        {g.promos.map((p) => (
          <div key={p.id}>
            {t.promoLine(p.store, p.title, formatDate(p.validTo, true))}{" "}
            <a href={p.url} target="_blank" rel="noopener noreferrer">
              {t.promoOpen}
            </a>
          </div>
        ))}
      </div>
    ) : null;
  const item = (g: LiveGoal) => ({
    id: g.id,
    name: g.name,
    saved: g.saved,
    target: g.target,
    savedNode: (
      <NumberRef id="goal_saved" refId={g.id}>
        {money(g.saved)}
      </NumberRef>
    ),
    why: g.why ? `«${g.why}»` : undefined,
    extra: promoBlock(g),
    ...withFund(g, g.linked ? linkedItem(g) : ordinaryItem(g)),
  });
  const withFund = <T extends { lines: React.ReactNode[] }>(g: LiveGoal, x: T): T =>
    g.fund ? { ...x, lines: [fundLine(g), ...x.lines] } : x;
  const linkedItem = (g: LiveGoal) => ({
    lines: linkedLines(g),
    actions: (
      <div className="nav-actions">
        <button
          className="nav-secondary"
          onClick={() =>
            go("profile", {
              section: "finance",
              focus: g.accountId ? accountAnchor(g.accountId) : "accounts",
            })
          }
        >
          {t.openAccount}
        </button>
        <button
          className="nav-text-button"
          disabled={unlink.isPending}
          onClick={async () => {
            if (await askConfirm(t.unlinkConfirm(g.accountName ?? ""))) unlink.mutate(g.id);
          }}
        >
          {t.unlink}
        </button>
        {whyButton(g)}
        {deleteButton(g)}
      </div>
    ),
  });
  const ordinaryItem = (g: LiveGoal) => ({
    lines: [
      <>
        {g.monthly > 0 ? ru.rest.goals.perMonth(money(g.monthly)) : ru.rest.goals.noMonthly} ·{" "}
        {ru.rest.goals.term} {formatMonth(g.deadline)}
      </>,
      outlookLine(g),
      g.monthly > 0
        ? t.thisMonthOf(money(Math.max(0, g.savedThisMonth ?? 0)), money(g.monthly))
        : t.thisMonth(money(Math.max(0, g.savedThisMonth ?? 0))),
      <ContributionHistory goal={g} accounts={accounts} notify={notify} />,
    ],
    actions: (
      <div className="nav-actions">
        <button className="nav-primary" onClick={() => setInvesting(g.id)}>
          {t.invest}
        </button>
        {g.saved > 0 && (
          <button className="nav-secondary" onClick={() => setTaking(g.id)}>
            {t.take}
          </button>
        )}
        <button className="nav-text-button" onClick={() => setLinking(g.id)}>
          {t.link}
        </button>
        {whyButton(g)}
        {deleteButton(g)}
      </div>
    ),
  });
  const dreamItem = (d: (typeof dreams)[number]) => {
    const sum = dreamTotals(d);
    return {
      id: `dream-${d.id}`,
      name: d.name,
      saved: sum.saved,
      target: sum.target,
      note: dreamNote(d),
      why: d.why ? `«${d.why}»` : undefined,
      lines: [
        <DreamStages
          key="stages"
          dream={d}
          canInvest={(id) => goals.some((g) => g.id === id && !g.linked)}
          onInvest={setInvesting}
        />,
      ],
      actions: <DreamActions dream={d} free={freeGoals} notify={notify} />,
    };
  };
  return (
    <GoalsScreen
      summary={
        goals.length || dreams.length
          ? `${ru.rest.goals.summary(plainGoals.length + dreams.length, money(goals.reduce((a, g) => a + g.saved, 0)))}${
              onGoalAccounts > 0 ? ` · ${ru.savings.onGoalAccounts(money(onGoalAccounts))}` : ""
            }`
          : ""
      }
      actions={
        <>
          <button className="nav-primary" onClick={() => setFormOpen(true)}>
            <Plus size={17} /> {t.add}
          </button>
          <button className="nav-secondary" onClick={() => setDreamFormOpen(true)}>
            <Plus size={17} /> {ru.dream.add}
          </button>
        </>
      }
      goals={[...plainGoals.map(item), ...dreams.map(dreamItem)]}
      empty={
        <Missing action={t.add} onAction={() => setFormOpen(true)}>
          {t.empty}
        </Missing>
      }
      below={
        <>
          {dreamFormOpen && (
            <Panel title={ru.dream.add}>
              <DreamForm
                onDone={() => {
                  setDreamFormOpen(false);
                  qc.invalidateQueries({ queryKey: ["dreams"] });
                  notify(ru.dream.saved);
                }}
                onCancel={() => setDreamFormOpen(false)}
              />
            </Panel>
          )}
          {investing && (
            <ContributeDialog
              key={investing}
              goal={goals.find((g) => g.id === investing)!}
              accounts={accounts}
              today={today}
              onClose={() => setInvesting(null)}
              onProfile={() => go("profile", { section: "finance", focus: "accounts" })}
              notify={notify}
            />
          )}
          {taking && (
            <ContributeDialog
              take
              key={taking}
              goal={goals.find((g) => g.id === taking)!}
              accounts={accounts}
              today={today}
              onClose={() => setTaking(null)}
              onProfile={() => go("profile", { section: "finance", focus: "accounts" })}
              notify={notify}
            />
          )}
          {linking && goals.some((g) => g.id === linking) && (
            <Panel title={t.linkTitle(goals.find((g) => g.id === linking)!.name)}>
              <GoalLinkForm
                key={linking}
                goalId={linking}
                notify={notify}
                onDone={() => setLinking(null)}
              />
            </Panel>
          )}
          {whyOf && goals.some((g) => g.id === whyOf) && (
            <Panel title={t.whyTitle(goals.find((g) => g.id === whyOf)!.name)}>
              <GoalWhyForm
                key={whyOf}
                goal={goals.find((g) => g.id === whyOf)!}
                notify={notify}
                onDone={() => setWhyOf(null)}
              />
            </Panel>
          )}
          {formOpen && (
            <Panel title={t.add}>
              <GoalForm
                today={today}
                notify={notify}
                onDone={() => setFormOpen(false)}
                onCancel={() => setFormOpen(false)}
              />
            </Panel>
          )}
        </>
      }
    />
  );
}
