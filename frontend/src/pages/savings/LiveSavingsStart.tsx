import { localeOf } from "@/shared/i18n/lang";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { SavingsStart, SavingsStep, SpendLimit } from "@/shared/api/types";
import { Loading } from "@/shared/ui/kit";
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
import { NumberRef } from "@/entities/explain";
import { Missing } from "@/shared/ui/common";
import { useWrite } from "@/shared/ui/hooks";
import type { LiveProps } from "@/shared/model/types";
import "@/widgets/profile/savings.css";

const t = ru.savingsStart;
const money = (n: number) => formatMoney(Math.round(n));

/** What the limit window is opened for. */
type Target = {
  kind: "place" | "group" | "category";
  ref: string | null;
  name: string;
  monthly: number;
  /** The place's calm month (lower quartile of the last full months); only for places with enough history. */
  calm?: number | null;
  target: SpendLimit | null;
  keys: string[];
  byMonth?: { month: string; amount: number }[];
};

export function LiveSavingsStart({ go, notify }: LiveProps) {
  const data = useQuery(q.savingsStart);
  const [tab, setTab] = useState<"places" | "categories">("places");
  const [open, setOpen] = useState<Target | null>(null);
  const paid = (r: unknown) => {
    const xp = (r as { xp?: number })?.xp;
    if (xp) notify(`+${xp} XP`);
  };
  const act = useWrite((run: () => Promise<unknown>) => run(), paid);
  if (data.isPending) return <Loading />;
  if (!data.data)
    return (
      <p role="alert">
        {ru.common.loadError}{" "}
        <button type="button" className="nav-secondary" onClick={() => data.refetch()}>
          {ru.common.retry}
        </button>
      </p>
    );
  const d = data.data;
  const placeTarget = (p: SavingsStart["places"][number]): Target => ({
    kind: "place",
    ref: p.key,
    name: p.name,
    monthly: p.monthly,
    calm: p.calm,
    target: p.target,
    keys: p.keys,
    byMonth: p.byMonth,
  });
  const doStep = (s: SavingsStep) => {
    if (s.kind === "subs")
      document.getElementById("sv-subs")?.scrollIntoView({ behavior: "smooth", block: "start" });
    else if (s.kind === "weekly") act.mutate(() => api.savingsDone(s.id));
    else if (s.kind === "place") {
      const p = d.places.find((x) => x.key === s.ref);
      if (p) setOpen(placeTarget(p));
    } else {
      const g = d.groups.find((x) => String(x.id) === s.ref);
      setOpen({
        kind: "group",
        ref: s.ref,
        name: s.name ?? "",
        monthly: s.amount ?? 0,
        target: g?.target ?? null,
        keys: s.keys ?? [],
      });
    }
  };
  const share = Math.round(d.uncoveredShare * 100);
  return (
    <div className="sv">
      <div className="sv-col">
        {d.potential === null ? (
          <Missing action={t.upload} onAction={() => go("transactions", { import: "1" })}>
            {t.lowData}
          </Missing>
        ) : (
          <section className="sv-hero" aria-label={t.potential}>
            <h2>{t.potential}</h2>
            <p>
              <NumberRef id="savings_potential">
                <strong>{money(d.potential)}</strong>
              </NumberRef>{" "}
              {t.perMonth}
            </p>
            <small>{t.basis(d.months)}</small>
          </section>
        )}
        {d.step && (
          <StepCard
            step={d.step}
            busy={act.isPending}
            onDo={() => doStep(d.step!)}
            onSkip={() => act.mutate(() => api.savingsSkip(d.step!.id))}
          />
        )}
        {!d.step && d.done.length > 0 && <p className="sv-alldone">{t.allDone}</p>}
        {d.done.length > 0 && (
          <ul className="sv-done">
            {d.done.map((x) => (
              <li key={x.id}>
                ✓{" "}
                {x.kind === "subs"
                  ? t.doneSubs
                  : x.kind === "weekly"
                    ? t.doneWeekly
                    : t.doneLimit(x.name ?? "")}
              </li>
            ))}
            {d.weekly && (
              <li>
                <button
                  type="button"
                  className="nav-text-button"
                  onClick={() => act.mutate(() => api.savingsWeekly(false))}
                >
                  {t.turnOff}
                </button>
              </li>
            )}
          </ul>
        )}
        {d.quickWins.length > 0 && (
          <section id="sv-subs" className="sv-block">
            <h2>{t.subs}</h2>
            <ul className="sv-list">
              {d.quickWins.map((w) => (
                <li key={w.key} className="sv-win">
                  <p>
                    <strong>{w.name}</strong>
                    <span>{money(w.monthly)}</span>
                  </p>
                  <div className="sv-choice" role="group" aria-label={w.name}>
                    {(["keep", "cancel"] as const).map((c) => (
                      <button
                        key={c}
                        type="button"
                        aria-pressed={w.decision === c}
                        onClick={() => act.mutate(() => api.savingsSubscription(w.key, c))}
                      >
                        {t[c]}
                      </button>
                    ))}
                    {w.decision === null && (
                      <button
                        type="button"
                        className="sv-not"
                        onClick={() => act.mutate(() => api.savingsSubscription(w.key, "not"))}
                      >
                        {t.notSub}
                      </button>
                    )}
                  </div>
                  {w.stillCharged && <p className="sv-ask">{t.stillCharged}</p>}
                  {w.decision === "cancel" && !w.stillCharged && <small>{t.howTo}</small>}
                  {w.perk && (
                    <details className="sv-perk">
                      <summary>{t.perk(w.perk.service)}</summary>
                      <p>{t.perkCondition(w.perk.condition)}</p>
                      <p>{w.perk.text}</p>
                      <small>{t.perkSource(w.perk.pageIs, dayWords(w.perk.checkedOn))}</small>
                      <a href={w.perk.url} target="_blank" rel="noopener noreferrer">
                        {t.perkOpen}
                      </a>
                    </details>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
      <div className="sv-col">
        {(d.places.length > 0 || d.categories.length > 0) && (
          <section className="sv-block">
            <h2>{t.where}</h2>
            <div className="nv-switch" role="group" aria-label={t.where}>
              {(["places", "categories"] as const).map((k) => (
                <button key={k} type="button" aria-pressed={tab === k} onClick={() => setTab(k)}>
                  {t[k]}
                </button>
              ))}
            </div>
            <ul className="sv-list">
              {tab === "places"
                ? d.places
                    .slice(0, 5)
                    .map((p) => (
                      <Row
                        key={p.key}
                        name={p.name}
                        monthly={p.monthly}
                        max={d.places[0].monthly}
                        note={t.visit(p.visits, money(p.average))}
                        limit={p.target}
                        onOpen={() => setOpen(placeTarget(p))}
                      />
                    ))
                : d.categories.slice(0, 5).map((c) => (
                    <Row
                      key={c.id}
                      name={c.name}
                      monthly={c.monthly}
                      max={d.categories[0].monthly}
                      limit={c.target}
                      onOpen={() =>
                        setOpen({
                          kind: "category",
                          ref: c.id,
                          name: c.name,
                          monthly: c.monthly,
                          target: c.target,
                          keys: [],
                        })
                      }
                    />
                  ))}
            </ul>
            {tab === "places" && d.places.length === 0 && <p className="nav-small">{t.noPlaces}</p>}
            {tab === "places" && share > 0 && (
              <p className="nav-small sv-uncovered">
                {t.uncovered(share)}
                <button
                  type="button"
                  className="nav-text-button"
                  onClick={() => setTab("categories")}
                >
                  {t.showCategories}
                </button>
              </p>
            )}
          </section>
        )}
        <button
          type="button"
          className="nav-secondary sv-more"
          onClick={() => go("forecast", { focus: "ideas" })}
        >
          {t.more}
        </button>
      </div>
      <Dialog open={!!open} onOpenChange={(v) => !v && setOpen(null)}>
        <DialogContent className="navigator nav-dialog" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{open?.name}</DialogTitle>
          </DialogHeader>
          {open && (
            <LimitForm
              key={`${open.kind}:${open.ref}`}
              item={open}
              others={d.places.filter((p) => p.key !== open.ref)}
              cutShare={d.cutShare}
              busy={act.isPending}
              run={(f) => act.mutate(f, { onSuccess: () => setOpen(null) })}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function StepCard({
  step,
  busy,
  onDo,
  onSkip,
}: {
  step: SavingsStep;
  busy: boolean;
  onDo: () => void;
  onSkip: () => void;
}) {
  const sum = money(step.amount ?? 0);
  // a place names itself: its visits and sum stand in the list below, once
  const [title, text, cta] =
    step.kind === "place"
      ? [t.placeTitle(step.name ?? ""), null, t.setLimit]
      : step.kind === "subs"
        ? [t.subsTitle, t.subsText(sum), t.sortSubs]
        : step.kind === "group"
          ? [t.groupTitle(step.name ?? ""), t.groupText(sum), t.setLimit]
          : [t.weeklyTitle, t.weeklyText, t.turnOn];
  return (
    <section className="sv-step">
      <div className="sv-dots" role="img" aria-label={t.stepOf(step.index, step.total)}>
        {Array.from({ length: step.total }, (_, i) => (
          <i key={i} className={i < step.index - 1 ? "done" : i === step.index - 1 ? "now" : ""} />
        ))}
      </div>
      <div className="sv-step-head">
        <h2>{title}</h2>
        <small>+{step.xp} XP</small>
      </div>
      {text && <p>{text}</p>}
      <div className="sv-actions">
        <button type="button" className="nav-primary" disabled={busy} onClick={onDo}>
          {cta}
        </button>
        <button type="button" className="nav-secondary" disabled={busy} onClick={onSkip}>
          {t.later}
        </button>
      </div>
    </section>
  );
}

function Row({
  name,
  monthly,
  max,
  note,
  limit,
  onOpen,
}: {
  name: string;
  monthly: number;
  max: number;
  note?: string;
  limit: SpendLimit | null;
  onOpen: () => void;
}) {
  return (
    <li>
      <button type="button" className="sv-row" onClick={onOpen}>
        <span className="sv-row-head">
          <strong>{name}</strong>
          <span>{money(monthly)}</span>
        </span>
        <span className="sv-bar" aria-hidden="true">
          <i style={{ width: `${max ? Math.max(4, (monthly / max) * 100) : 0}%` }} />
        </span>
        {(note || limit) && (
          <span className="sv-row-note">
            <span>{note}</span>
            {limit && (
              <em className={limit.spent > limit.limit ? "over" : ""}>
                {t.limit(money(limit.spent), money(limit.limit))}
              </em>
            )}
          </span>
        )}
      </button>
    </li>
  );
}

function LimitForm({
  item,
  others,
  cutShare,
  busy,
  run,
}: {
  item: Target;
  others: SavingsStart["places"];
  cutShare: number;
  busy: boolean;
  run: (f: () => Promise<unknown>) => void;
}) {
  const suggested = Math.round((item.calm ?? item.monthly * (1 - cutShare)) / 100) * 100;
  const [limit, setLimit] = useState(String(item.target?.limit ?? suggested));
  const [merging, setMerging] = useState(false);
  const [picked, setPicked] = useState<string[]>([]);
  const [label, setLabel] = useState(item.name);
  const top = Math.max(1, ...(item.byMonth ?? []).map((m) => m.amount));
  const save = async () => {
    const value = Number(limit);
    let ref = item.ref;
    if (ref === null) ref = String((await api.savingsGroup(item.name, item.keys)).id);
    return api.savingsTarget(item.kind, ref, value);
  };
  const merge = () =>
    api.savingsMerge(
      [...item.keys, ...others.filter((p) => picked.includes(p.key)).flatMap((p) => p.keys)],
      item.ref!,
      label.trim() || item.name,
    );
  if (merging)
    return (
      <form
        className="sv-form"
        onSubmit={(e) => {
          e.preventDefault();
          run(merge);
        }}
      >
        <ul className="sv-pick">
          {others.map((p) => (
            <li key={p.key}>
              <label>
                <input
                  type="checkbox"
                  className="nav-checkbox"
                  checked={picked.includes(p.key)}
                  onChange={(e) =>
                    setPicked(
                      e.target.checked ? [...picked, p.key] : picked.filter((k) => k !== p.key),
                    )
                  }
                />
                {p.name}
              </label>
            </li>
          ))}
        </ul>
        <label>
          {t.mergeName}
          <input value={label} maxLength={80} onChange={(e) => setLabel(e.target.value)} />
        </label>
        <small>{t.mergeNote}</small>
        <DialogActions>
          <button type="submit" className="nav-primary" disabled={busy || !picked.length}>
            {t.merge}
          </button>
        </DialogActions>
      </form>
    );
  return (
    <form
      className="sv-form"
      onSubmit={(e) => {
        e.preventDefault();
        run(save);
      }}
    >
      {item.byMonth && item.byMonth.length > 0 && (
        <ul className="sv-months">
          {item.byMonth.map((m) => (
            <li key={m.month}>
              <span>{money(m.amount)}</span>
              <i style={{ height: `${(Math.max(0, m.amount) / top) * 56}px` }} />
              <small>
                {new Date(`${m.month}-01T00:00:00`).toLocaleDateString(localeOf(), {
                  month: "short",
                })}
              </small>
            </li>
          ))}
        </ul>
      )}
      <label>
        {t.monthLimit}
        <MoneyInput required min={1} value={limit} onValueChange={(v) => setLimit(String(v))} />
      </label>
      <small>
        {item.calm != null
          ? t.hintCalm(money(item.monthly), money(item.calm))
          : t.hint(money(item.monthly), Math.round(cutShare * 100))}
      </small>
      {item.kind === "place" && (
        <p className="sv-links">
          {others.length > 0 && (
            <button type="button" className="nav-text-button" onClick={() => setMerging(true)}>
              {t.sameAs}
            </button>
          )}
          <button
            type="button"
            className="nav-text-button"
            onClick={() => run(() => api.savingsHide(item.keys))}
          >
            {t.hide}
          </button>
        </p>
      )}
      <DialogActions>
        <button type="submit" className="nav-primary" disabled={busy}>
          {t.save}
        </button>
        {item.target && (
          <button
            type="button"
            className="nav-secondary"
            onClick={() => run(() => api.savingsUntarget(item.target!.id))}
          >
            {t.removeLimit}
          </button>
        )}
      </DialogActions>
    </form>
  );
}
