import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, q } from "@/api/client";
import type { ScenarioItem, ScenarioParam } from "@/api/types";
import { MoneyInput } from "@/components/ui/money-input";
import { ru } from "@/i18n/ru";
import { Result } from "../reserve/Stress";
import type { LiveProps } from "../types";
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

function ParamField({
  p,
  value,
  onChange,
}: {
  p: ScenarioParam;
  value: string;
  onChange: (v: string) => void;
}) {
  const label = (
    <span>
      {p.label}, {t.units[p.unit]}
      {!p.required && <span className="nav-small"> · {t.optional}</span>}
    </span>
  );
  return (
    <label className="nav-field">
      {label}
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
    </label>
  );
}

function Calc({ s, go }: { s: ScenarioItem; go: LiveProps["go"] }) {
  const detail = useQuery(q.scenarioDetail(s.id));
  const [vals, setVals] = useState<Record<string, string>>({});
  const run = useMutation({
    mutationFn: () => {
      const params: Record<string, number> = {};
      for (const [k, v] of Object.entries(vals)) if (v.trim() !== "") params[k] = Number(v);
      return api.scenarioRun(s.id, params);
    },
  });
  const calc = detail.data?.calc;
  if (detail.isError)
    return (
      <p className="nav-error" role="alert">
        {detail.error.message}
      </p>
    );
  if (!calc) return <p className="nav-small">{t.loading}</p>;
  return (
    <section className="sc-calc" aria-label={t.calcTitle}>
      <h3>{t.calcTitle}</h3>
      <p className="nav-small">{t.calcLead}</p>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          run.mutate();
        }}
      >
        {calc.params.map((p) => (
          <ParamField
            key={p.key}
            p={p}
            value={vals[p.key] ?? ""}
            onChange={(v) => setVals((x) => ({ ...x, [p.key]: v }))}
          />
        ))}
        <button type="submit" className="nav-primary" disabled={run.isPending}>
          {run.isPending ? t.running : t.run}
        </button>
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
          {s.hasCalc ? <Calc s={s} go={go} /> : <p className="nav-small">{t.catalogOnlyHint}</p>}
        </div>
      )}
    </li>
  );
}
