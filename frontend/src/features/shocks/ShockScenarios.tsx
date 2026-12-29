import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { ScenarioPreset, ScenarioResult } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { money } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";

const t = ru.live.shocks;
/** The macro figures as shocks, not as inputs of the forecast (the server: catalog.PRESETS). */
const IDS = ["fx20", "inf5", "job3"] as const;
type Id = (typeof IDS)[number];
/** The row «Вероятность кассового разрыва» of the server's list of changes. */
const CHANCE_ROW = 3;

const lowest = (points: ScenarioResult["base"]) =>
  points.length ? Math.min(...points.map((p) => p.p50)) : null;

/** «Что если»: a ready-made shock, the lowest balance and the chance of a cash gap before and after (POST /scenarios/run). */
export function ShockScenarios() {
  const presets = useQuery(q.scenarioPresets);
  // a chance is shown only once the history is long enough for it (ADR-0003), as everywhere else
  const probabilistic = useQuery(q.resilience).data?.probabilistic ?? false;
  const [picked, setPicked] = useState<Id | null>(null);
  const run = useMutation({ mutationFn: (p: ScenarioPreset) => api.scenarioRun(p.shocks) });
  const list = IDS.map((id) => presets.data?.find((p) => p.id === id)).filter(
    (p): p is ScenarioPreset => !!p,
  );
  if (!list.length) return null;
  const data = run.data;
  const chance = data?.deltas[CHANCE_ROW];
  const base = data ? lowest(data.base) : null;
  const then = data ? lowest(data.scenario) : null;
  return (
    <Panel title={t.title} anchor="shocks">
      <p className="nav-small">{t.lead}</p>
      <div className="nav-mode-switch" role="group" aria-label={t.title}>
        {list.map((p) => (
          <button
            key={p.id}
            type="button"
            className={picked === p.id ? "active" : ""}
            aria-pressed={picked === p.id}
            onClick={() => {
              setPicked(p.id as Id);
              run.mutate(p);
            }}
          >
            {t.names[p.id as Id]}
          </button>
        ))}
      </div>
      {picked && <p className="nav-small">{t.assumptions[picked]}</p>}
      {run.isPending && <p className="nav-small">{t.running}</p>}
      {run.isError && <p className="nav-small">{t.failed}</p>}
      {data && !run.isPending && base !== null && then !== null && (
        <>
          <p>
            {t.lowest}: {t.now} {money(base)}, {t.then} {money(then)}
          </p>
          {probabilistic && chance && (
            <p>
              {t.chance}: {t.now} {chance.base}, {t.then} {chance.scenario}
            </p>
          )}
        </>
      )}
    </Panel>
  );
}
