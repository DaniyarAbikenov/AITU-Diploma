import { useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, q } from "@/api/client";
import type { DecisionTreeRequest, TreeNode } from "@/api/types";
import { MoneyInput } from "@/components/ui/money-input";
import { ru } from "@/i18n/ru";
import { Panel } from "../../shared";
import { readTags, saveTags } from "./filter";
import { ParamField } from "./ScenarioCard";
import { TreeBoard } from "./TreeBoard";
import { TreePath } from "./TreePath";
import "./scenarios.css";
import "./tree.css";

const t = ru.tree;
const JOB_LOSS = "cat-018";
/** The length of the search the form starts with; the person changes it. */
const SEARCH_MONTHS = "6";

const numbers = (vals: Record<string, string>) =>
  Object.fromEntries(
    Object.entries(vals)
      .filter(([, v]) => v.trim() !== "")
      .map(([k, v]) => [k, Number(v)]),
  );

/** A shock, the moves the person's resources allow as a tree, and the picked path month by month. */
export function LiveTree() {
  const cat = useQuery(q.scenarioCatalog);
  const [shockId, setShockId] = useState(JOB_LOSS);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [used, setUsed] = useState<string[]>([]);
  const [tags, setTags] = useState<string[]>(readTags);
  const [depth, setDepth] = useState(3);
  const [path, setPath] = useState<string[] | undefined>();
  const [starts, setStarts] = useState<Record<string, number>>({});
  const detail = useQuery(q.scenarioDetail(shockId));
  const calc = detail.data?.calc;
  const shocks = useMemo(
    () =>
      (cat.data?.scenarios ?? []).filter(
        (s) => s.hasCalc && (s.kind === "shock" || s.kind === "macro"),
      ),
    [cat.data],
  );
  const shown = (key: string, fallback?: number | null) =>
    vals[key] ?? (fallback != null ? String(fallback) : key === "months" ? SEARCH_MONTHS : "");
  const params = numbers(
    Object.fromEntries((calc?.params ?? []).map((p) => [p.key, shown(p.key, p.default)])),
  );
  const ready = !!calc && calc.params.every((p) => !p.required || p.key in params);
  const req: DecisionTreeRequest = {
    shockId,
    params,
    tags,
    inputs: numbers(inputs),
    depth,
    path,
    starts,
  };
  const tree = useQuery({
    queryKey: ["scenarios", "tree", req],
    queryFn: () => api.decisionTree(req),
    enabled: ready,
    placeholderData: keepPreviousData,
  });
  const data = tree.data;
  const reset = () => {
    setPath(undefined);
    setStarts({});
  };
  // a field stays on screen after its move got the number it was waiting for
  const fields = [...new Set([...used, ...(data?.waiting.flatMap((w) => w.inputs) ?? [])])];
  if (data?.moves.some((m) => m.id === "move") && !fields.includes("new_rent"))
    fields.push("new_rent");
  const setInput = (key: string, v: string) => {
    setUsed((u) => (u.includes(key) ? u : [...u, key]));
    setInputs((x) => ({ ...x, [key]: v }));
  };
  const freeTime = tags.includes("free_time");
  const inputLabels = t.inputs as Record<string, string>;
  return (
    <>
      <Panel title={t.title}>
        <p className="nav-small">{t.lead}</p>
        <div className="tr-controls">
          <label className="nav-field">
            <span>{t.shock}</span>
            <select
              value={shockId}
              onChange={(e) => {
                setShockId(e.target.value);
                setVals({});
                reset();
              }}
            >
              {shocks.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title}
                </option>
              ))}
            </select>
          </label>
          {calc?.params.map((p) => (
            <ParamField
              key={p.key}
              p={p}
              value={shown(p.key, p.default)}
              sign="₸"
              fromData={vals[p.key] === undefined && p.default != null}
              onChange={(v) => setVals((x) => ({ ...x, [p.key]: v }))}
            />
          ))}
          <label className="nav-field">
            <span>{t.depth}</span>
            <select value={depth} onChange={(e) => setDepth(Number(e.target.value))}>
              {[2, 3, 4].map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="sc-check">
          <input
            type="checkbox"
            checked={freeTime}
            onChange={() => {
              const next = freeTime
                ? tags.filter((x) => x !== "free_time")
                : [...tags, "free_time"];
              setTags(next);
              saveTags(next);
              reset();
            }}
          />
          {t.freeTime}
        </label>
        {(fields.length > 0 || (data?.waiting.length ?? 0) > 0) && (
          <details className="sc-profile">
            <summary>
              {t.waiting} · {data?.waiting.length ?? 0}
            </summary>
            <ul className="rs-list nav-small">
              {data?.waiting.map((w) => (
                <li key={w.id}>
                  <strong>{w.title}:</strong> {w.why}
                </li>
              ))}
            </ul>
            <div className="tr-controls">
              {fields.map((key) => (
                <label key={key} className="nav-field">
                  <span>{inputLabels[key]}</span>
                  {key === "benefit_months" ? (
                    <input
                      type="number"
                      inputMode="numeric"
                      min={1}
                      max={60}
                      value={inputs[key] ?? ""}
                      onChange={(e) => setInput(key, e.target.value)}
                    />
                  ) : (
                    <MoneyInput
                      name={key}
                      value={inputs[key] ?? ""}
                      min={0}
                      inputMode="numeric"
                      onValueChange={(v) => setInput(key, v)}
                    />
                  )}
                </label>
              ))}
            </div>
          </details>
        )}
      </Panel>
      {(detail.isError || tree.isError) && (
        <p className="nav-error" role="alert">
          {(detail.error ?? tree.error)?.message}
        </p>
      )}
      {!ready && calc && <p className="nav-small">{t.needMonths}</p>}
      {ready && !data && !tree.isError && <p className="nav-small">{t.loading}</p>}
      {data && data.missing.length > 0 && <p className="nav-small">{t.missing}</p>}
      {data?.tree && !tree.isError && (
        <>
          <Panel title={t.board}>
            {data.moves.length === 0 && <p className="nav-small">{t.noMoves}</p>}
            <TreeBoard
              data={data as typeof data & { tree: TreeNode }}
              onPick={(p) => {
                setPath(p);
                setStarts({});
              }}
            />
          </Panel>
          <Panel title={t.pathTitle}>
            <TreePath data={data} onStart={(id, m) => setStarts((s) => ({ ...s, [id]: m }))} />
            <p className="nav-small">
              {t.specialist}. {t.note} {data.assumptions.join(" ")}
            </p>
          </Panel>
        </>
      )}
    </>
  );
}
