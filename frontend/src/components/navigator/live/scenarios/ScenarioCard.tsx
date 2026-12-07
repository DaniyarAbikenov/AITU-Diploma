import { useState } from "react";
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { api, q } from "@/api/client";
import type { Currency, ScenarioItem, ScenarioParam, ScenarioRequest } from "@/api/types";
import { MoneyInput } from "@/components/ui/money-input";
import { ru } from "@/i18n/ru";
import { Result } from "../reserve/Stress";
import type { LiveProps } from "../types";
import type { TrayItem } from "./compare";
import { missingTags } from "./filter";

const t = ru.scenarios;

/** The line a person must see before relying on a scenario: a specialist, or «modelling, not a recommendation». */
export function Disclaimers({
  s,
}: {
  s: Pick<ScenarioItem, "needsSpecialist" | "specialist" | "investment">;
}) {
  return (
    <>
      {s.needsSpecialist && (
        <p className="sc-warn" role="note">
          {t.specialistLine(s.specialist.map((x) => t.specialist[x]).join(" / "))}
        </p>
      )}
      {s.investment && (
        <p className="sc-warn" role="note">
          {t.investment}
        </p>
      )}
    </>
  );
}

function Impact({ s }: { s: ScenarioItem }) {
  const arrow = { up: "↑", down: "↓", both: "↕" } as const;
  return (
    <span className="sc-impact" title={s.impactText}>
      {s.impact.map((i) => (
        <span
          key={`${i.area}-${i.dir}`}
          className="sc-chip"
          aria-label={`${t.area[i.area]}${i.dir ? `: ${t.dir[i.dir]}` : ""}`}
        >
          {t.area[i.area]} {i.dir ? arrow[i.dir] : ""}
        </span>
      ))}
    </span>
  );
}

export function ParamField({
  p,
  value,
  onChange,
  sign,
  fromData,
}: {
  p: ScenarioParam;
  value: string;
  onChange: (v: string) => void;
  sign: string;
  fromData: boolean;
}) {
  const unit = p.unit === "kzt" ? sign : t.units[p.unit];
  return (
    <label className="nav-field">
      <span>
        {p.label}, {unit}
        {!p.required && <span className="nav-small"> · {t.optional}</span>}
      </span>
      {p.unit === "kzt" ? (
        <MoneyInput
          name={p.key}
          value={value}
          min={p.min ?? 0}
          max={p.max ?? undefined}
          onValueChange={onChange}
          inputMode="numeric"
        />
      ) : (
        <input
          name={p.key}
          type="number"
          inputMode="decimal"
          min={p.min ?? undefined}
          max={p.max ?? undefined}
          step={p.unit === "months" ? 1 : "any"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
      {p.hint && <span className="nav-small">{p.hint}</span>}
      {fromData && p.defaultReason && (
        <span className="nav-small">{t.defaultFrom(p.defaultReason)}</span>
      )}
    </label>
  );
}

function Calc({
  s,
  go,
  marked,
  inTray,
  onAdd,
}: {
  s: ScenarioItem;
  go: LiveProps["go"];
  marked: string[];
  inTray: boolean;
  onAdd: (item: TrayItem) => void;
}) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const [currency, setCurrency] = useState<Currency>("KZT");
  const [incomeId, setIncomeId] = useState("");
  const [accountId, setAccountId] = useState("");
  const detail = useQuery({
    ...q.scenarioDetail(s.id, currency, accountId || undefined),
    placeholderData: keepPreviousData,
  });
  const calc = detail.data?.calc;
  const choices = detail.data?.choices;
  const scope = calc?.scope ?? [];
  const shown = (p: ScenarioParam) => vals[p.key] ?? (p.default != null ? String(p.default) : "");
  const request = (): ScenarioRequest => {
    const params: Record<string, number> = {};
    for (const p of calc?.params ?? []) {
      const v = shown(p);
      if (v.trim() !== "") params[p.key] = Number(v);
    }
    return {
      params,
      currency: calc?.money ? currency : undefined,
      incomeId: scope.includes("income") && incomeId ? incomeId : undefined,
      accountId: scope.includes("account") && accountId ? accountId : undefined,
      tags: marked,
    };
  };
  const run = useMutation({ mutationFn: () => api.scenarioRun(s.id, request()) });
  const pickIncome = (id: string) => {
    setIncomeId(id);
    const cur = choices?.incomes.find((i) => i.id === id)?.currency;
    if (cur) setCurrency(cur);
  };
  const pickAccount = (id: string) => {
    setAccountId(id);
    const cur = choices?.accounts.find((a) => a.id === id)?.currency;
    if (cur) setCurrency(cur);
  };
  if (detail.isError)
    return (
      <p className="nav-error" role="alert">
        {detail.error.message}
      </p>
    );
  if (!calc) return <p className="nav-small">{t.loading}</p>;
  const unmet = (detail.data?.applicability ?? []).filter((c) => !c.met && !marked.includes(c.tag));
  return (
    <section className="sc-calc" aria-label={t.calcTitle}>
      <h3>{t.calcTitle}</h3>
      <p className="nav-small">{t.calcLead}</p>
      {(detail.data?.applicability?.length ?? 0) > 0 && (
        <div className="nav-small">
          <strong>{t.conditions}:</strong>
          <ul className="rs-list">
            {detail.data?.applicability?.map((c) => (
              <li key={c.tag}>
                {c.label} ·{" "}
                {c.met || marked.includes(c.tag) ? (c.reason ?? t.conditionMet) : t.conditionNot}
              </li>
            ))}
          </ul>
        </div>
      )}
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          run.mutate();
        }}
      >
        {calc.money && choices && (
          <label className="nav-field">
            <span>{t.currency}</span>
            <select value={currency} onChange={(e) => setCurrency(e.target.value as Currency)}>
              {choices.currencies.map((c) => (
                <option key={c} value={c}>
                  {t.currencyName[c]}
                </option>
              ))}
            </select>
            <span className="nav-small">{t.currencyHint}</span>
          </label>
        )}
        {scope.includes("income") && choices && (
          <label className="nav-field">
            <span>{t.income}</span>
            <select value={incomeId} onChange={(e) => pickIncome(e.target.value)}>
              <option value="">{t.incomeAll}</option>
              {choices.incomes.map((i) => (
                <option key={i.id} value={i.id}>
                  {t.incomeLine(i.name, i.currency, i.monthly)}
                </option>
              ))}
            </select>
          </label>
        )}
        {scope.includes("account") && choices && (
          <label className="nav-field">
            <span>{t.account}</span>
            <select value={accountId} onChange={(e) => pickAccount(e.target.value)}>
              <option value="">{t.accountAll}</option>
              {choices.accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} · {a.currency}
                </option>
              ))}
            </select>
          </label>
        )}
        {calc.params.map((p) => (
          <ParamField
            key={p.key}
            p={p}
            value={shown(p)}
            sign={t.currencySign[currency]}
            fromData={vals[p.key] === undefined && p.default != null}
            onChange={(v) => setVals((x) => ({ ...x, [p.key]: v }))}
          />
        ))}
        {unmet.length > 0 && (
          <p className="sc-warn" role="note">
            {t.conditionsFail} {unmet.map((c) => c.label).join(", ")}.
          </p>
        )}
        <div className="sc-actions">
          <button type="submit" className="nav-primary" disabled={run.isPending}>
            {run.isPending ? t.running : t.run}
          </button>
          <button
            type="button"
            className="nav-secondary"
            disabled={inTray}
            onClick={() => onAdd({ id: s.id, title: s.title, req: request() })}
          >
            {inTray ? t.inCompare : t.addCompare}
          </button>
        </div>
      </form>
      {run.isError && (
        <p className="nav-error" role="alert">
          {run.error.message}
        </p>
      )}
      <div className="nav-small">
        <strong>{t.assumptions}:</strong>
        <ul className="rs-list">
          {calc.assumptions.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
      </div>
      {run.data && (
        <section aria-live="polite" aria-label={t.result}>
          <h3>{t.result}</h3>
          <Result r={run.data} go={go} />
          <Disclaimers s={run.data} />
          <p className="nav-small">{t.resultNote}</p>
        </section>
      )}
    </section>
  );
}

export function ScenarioCard({
  s,
  open,
  onToggle,
  have,
  tagLabel,
  note,
  categoryTitle,
  byId,
  go,
  marked,
  inTray,
  onAdd,
}: {
  s: ScenarioItem;
  open: boolean;
  onToggle: () => void;
  have: ReadonlySet<string>;
  tagLabel: Map<string, string>;
  note: string;
  categoryTitle: string;
  byId: Map<string, ScenarioItem>;
  go: LiveProps["go"];
  marked: string[];
  inTray: boolean;
  onAdd: (item: TrayItem) => void;
}) {
  const missing = missingTags(s, have);
  return (
    <li className={`sc-item sc-${s.kind}`}>
      <div className="sc-head">
        <div>
          <h3 className="sc-title">
            <span className="nav-small">№{s.no}</span> {s.title}
          </h3>
          <div className="sc-meta">
            <span className="sc-chip sc-kind" title={t.kindHint[s.kind]}>
              {t.kind[s.kind]}
            </span>
            <Impact s={s} />
            {s.hasCalc ? (
              <span className="sc-chip sc-calc-chip">{t.hasCalc}</span>
            ) : (
              <span className="sc-chip" title={t.catalogOnlyHint}>
                {t.catalogOnly}
              </span>
            )}
            {s.needsSpecialist && (
              <span
                className="sc-chip sc-star"
                title={t.specialistLine(s.specialist.map((x) => t.specialist[x]).join(" / "))}
              >
                *
              </span>
            )}
          </div>
          {missing.length > 0 && (
            <p className="nav-small">
              {t.needs}: {missing.map((m) => tagLabel.get(m) ?? m).join(", ")} · {t.notMine}
            </p>
          )}
        </div>
        <button type="button" className="nav-secondary" aria-expanded={open} onClick={onToggle}>
          {open ? t.close : t.open}
        </button>
      </div>
      {open && (
        <div className="sc-body">
          <Disclaimers s={s} />
          <p className="nav-small">
            {t.condition}: {s.conditions}
          </p>
          <p className="nav-small" title={t.prevalenceHint}>
            {t.prevalenceLine(t.prevalence[s.prevalence])} ({t.prevalenceHint.toLowerCase()})
          </p>
          <p className="nav-small">{categoryTitle}</p>
          {note && (
            <p className="nav-small">
              {t.categoryNote}: {note}
            </p>
          )}
          {s.overlaps.length > 0 && (
            <p className="nav-small">
              {t.overlaps}: {s.overlaps.map((id) => byId.get(id)?.title ?? id).join("; ")}.{" "}
              {t.overlapsNote}
            </p>
          )}
          {s.hasCalc ? (
            <Calc s={s} go={go} marked={marked} inTray={inTray} onAdd={onAdd} />
          ) : (
            <p className="nav-small">{t.catalogOnlyHint}</p>
          )}
        </div>
      )}
    </li>
  );
}
