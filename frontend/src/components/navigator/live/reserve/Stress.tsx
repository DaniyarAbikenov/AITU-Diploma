import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/api/client";
import type { StressRun } from "@/api/types";
import { formatPercent } from "@/lib/format";
import { ru } from "@/i18n/ru";
import { money } from "../../model";
import { NumberRef } from "../../explain/NumberRef";
import { Panel } from "../../shared";
import { Missing } from "../common";
import type { LiveProps } from "../types";

const t = ru.reserve.stress;
const months = ru.reserve.months;

const monthsOrBeyond = (v: number | null | undefined, horizon: number) =>
  v === null || v === undefined ? t.beyond(horizon) : months(v);

export function Result({ r, go }: { r: StressRun; go: LiveProps["go"] }) {
  if (r.missing.length || !r.cushionMonths || !r.runwayMonths || !r.gapProbability || !r.limit)
    return (
      <Missing
        action={
          r.missing.includes("cash") ? ru.reserve.cushion.fix : ru.reserve.cushion.fixExpenses
        }
        onAction={() => go(r.missing.includes("cash") ? "profile" : "payments")}
      >
        {t.missing}
      </Missing>
    );
  const worse = (a: number, b: number) => (b > a ? "rs-risk" : undefined);
  const rows: {
    key: string;
    label: string;
    base: React.ReactNode;
    stress: React.ReactNode;
    cls?: string;
  }[] = [
    {
      key: "cushion",
      label: t.cushion,
      base: <NumberRef id="cushion_months">{months(r.cushionMonths.base)}</NumberRef>,
      stress: months(r.cushionMonths.stress),
      cls: r.cushionMonths.stress < r.cushionMonths.base ? "rs-risk" : undefined,
    },
    {
      key: "runway",
      label: t.runway,
      base: monthsOrBeyond(r.runwayMonths.base, r.horizonMonths),
      stress: monthsOrBeyond(r.runwayMonths.stress, r.horizonMonths),
      cls: r.runwayMonths.stress !== null ? "rs-risk" : undefined,
    },
    {
      key: "probability",
      label: `${t.probability} ${t.horizon(r.horizonMonths)}`,
      base: <NumberRef id="gap_probability">{formatPercent(r.gapProbability.base)}</NumberRef>,
      stress: formatPercent(r.gapProbability.stress),
      cls: worse(r.gapProbability.base, r.gapProbability.stress),
    },
    {
      key: "limit",
      label: t.limit,
      base:
        r.limit.base === null ? "—" : <NumberRef id="safe_daily">{money(r.limit.base)}</NumberRef>,
      stress: r.limit.stress === null ? "—" : money(r.limit.stress),
      cls:
        r.limit.base !== null && r.limit.stress !== null && r.limit.stress < r.limit.base
          ? "rs-risk"
          : undefined,
    },
  ];
  return (
    <>
      <p className="nav-small">{t.effects}:</p>
      <ul className="rs-list">
        {r.effects.map((e) => (
          <li key={e}>{e}</li>
        ))}
      </ul>
      <div className="nv-scroll">
        <table className="rs-table">
          <thead>
            <tr>
              <th scope="col" />
              <th scope="col" className="rs-num">
                {t.base}
              </th>
              <th scope="col" className="rs-num">
                {t.stress}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((x) => (
              <tr key={x.key}>
                <th scope="row">{x.label}</th>
                <td className="rs-num">{x.base}</td>
                <td className={`rs-num ${x.cls ?? ""}`}>{x.stress}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {r.notes.map((n) => (
        <p className="nav-small" key={n}>
          {n}
        </p>
      ))}
    </>
  );
}

/** One button per scenario; the result shows what changes in the cushion, the chance of a cash gap and the daily limit. */
export function Stress({ go }: Pick<LiveProps, "go">) {
  const cat = useQuery(q.stressCatalog);
  const [id, setId] = useState<string | null>(null);
  const run = useQuery({
    queryKey: ["stress", "run", id],
    queryFn: () => api.stressRun(id!),
    enabled: id !== null,
    retry: false,
  });
  return (
    <Panel title={t.title}>
      <p className="nav-small">{t.lead}</p>
      {cat.isError && (
        <p className="nav-error" role="alert">
          {cat.error.message}
        </p>
      )}
      <div className="rs-chips" role="group" aria-label={t.pick}>
        {(cat.data?.scenarios ?? []).map((s) => (
          <button
            key={s.id}
            type="button"
            className="nav-secondary"
            aria-pressed={id === s.id}
            onClick={() => setId(id === s.id ? null : s.id)}
          >
            {s.title}
          </button>
        ))}
      </div>
      {id && run.isPending && <p className="nav-small">{t.loading}</p>}
      {id && run.isError && (
        <p className="nav-error" role="alert">
          {run.error.message}
        </p>
      )}
      {id && run.data && (
        <section aria-live="polite" aria-label={run.data.title}>
          <h3>{run.data.title}</h3>
          <p className="nav-small">{run.data.description}</p>
          {run.data.needsVerification && (
            <p className="nav-small">
              {t.check}: {run.data.needsVerification}
            </p>
          )}
          <Result r={run.data} go={go} />
        </section>
      )}
      {cat.data?.status === "temporary" && <p className="nav-small">{ru.reserve.temporary}</p>}
    </Panel>
  );
}
