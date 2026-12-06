import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { ru } from "@/i18n/ru";
import { Panel } from "../../shared";
import type { LiveProps } from "../types";
import { CompareTray } from "./CompareTray";
import { ScenarioCard } from "./ScenarioCard";
import { addToTray, type TrayItem } from "./compare";
import { applyFilters, changed, NO_FILTERS, readTags, saveTags, type Filters } from "./filter";
import "./scenarios.css";

const t = ru.scenarios;
const PAGE = 40;
const KINDS = ["all", "opportunity", "shock", "decision", "macro"] as const;

/** The catalogue of scenarios: search, filters by type, category and the person's profile, and a calculation for some. */
export function LiveScenarios({ go }: Pick<LiveProps, "go">) {
  const cat = useQuery(q.scenarioCatalog);
  const profile = useQuery(q.scenarioProfile);
  const [f, setF] = useState<Filters>(NO_FILTERS);
  const [manual, setManual] = useState<string[]>(readTags);
  const [shown, setShown] = useState(PAGE);
  const [tray, setTray] = useState<TrayItem[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);
  const set = (patch: Partial<Filters>) => {
    setF((x) => ({ ...x, ...patch }));
    setShown(PAGE);
  };
  const auto = useMemo(
    () => new Map((profile.data?.autoTags ?? []).map((a) => [a.tag, a.reason])),
    [profile.data],
  );
  const have = useMemo(() => new Set([...auto.keys(), ...manual]), [auto, manual]);
  const all = useMemo(() => cat.data?.scenarios ?? [], [cat.data]);
  const list = useMemo(() => applyFilters(all, f, have), [all, f, have]);
  const tagLabel = useMemo(
    () => new Map((cat.data?.tags ?? []).map((x) => [x.id, x.label])),
    [cat.data],
  );
  const byId = useMemo(() => new Map(all.map((s) => [s.id, s])), [all]);
  const categories = useMemo(
    () => new Map((cat.data?.categories ?? []).map((c) => [c.no, c])),
    [cat.data],
  );
  const toggle = (id: string) => {
    const next = manual.includes(id) ? manual.filter((x) => x !== id) : [...manual, id];
    setManual(next);
    saveTags(next);
    setShown(PAGE);
  };
  return (
    <>
      <Panel title={t.title}>
        <p className="nav-small">{t.lead}</p>
        {cat.data && <p className="nav-small">{cat.data.prevalenceNote}</p>}
        {cat.isError && (
          <p className="nav-error" role="alert">
            {cat.error.message}
          </p>
        )}
        {cat.isPending && <p className="nav-small">{t.loading}</p>}
        {cat.data && (
          <>
            <div className="sc-controls">
              <label className="nav-field sc-search">
                {t.searchLabel}
                <input
                  type="search"
                  value={f.query}
                  placeholder={t.search}
                  onChange={(e) => set({ query: e.target.value })}
                />
              </label>
              <label className="nav-field">
                {t.category}
                <select
                  value={String(f.category)}
                  onChange={(e) =>
                    set({ category: e.target.value === "all" ? "all" : Number(e.target.value) })
                  }
                >
                  <option value="all">{t.allCategories}</option>
                  {cat.data.categories.map((c) => (
                    <option key={c.no} value={c.no}>
                      {c.no}. {c.title}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="rs-chips" role="group" aria-label={t.kind.all}>
              {KINDS.map((k) => (
                <button
                  key={k}
                  type="button"
                  className="nav-secondary"
                  aria-pressed={f.kind === k}
                  title={k === "all" ? undefined : t.kindHint[k]}
                  onClick={() => set({ kind: k })}
                >
                  {t.kind[k]}
                </button>
              ))}
            </div>
            <div className="sc-checks">
              {(
                [
                  ["onlyMine", t.onlyMine],
                  ["onlyCalc", t.onlyCalc],
                  ["onlySpecialist", t.onlySpecialist],
                ] as const
              ).map(([k, label]) => (
                <label key={k} className="sc-check">
                  <input
                    type="checkbox"
                    checked={f[k]}
                    onChange={(e) => set({ [k]: e.target.checked })}
                  />
                  {label}
                </label>
              ))}
              {changed(f) > 0 && (
                <button type="button" className="nav-text-button" onClick={() => set(NO_FILTERS)}>
                  {t.reset}
                </button>
              )}
            </div>
            <details className="sc-profile">
              <summary>
                {t.profileTitle} · {t.profileCount(have.size)}
              </summary>
              <p className="nav-small">{t.profileLead}</p>
              <div className="sc-tags">
                {cat.data.tags.map((tag) => {
                  const fromData = auto.has(tag.id);
                  return (
                    <label
                      key={tag.id}
                      className="sc-check"
                      title={fromData ? auto.get(tag.id) : undefined}
                    >
                      <input
                        type="checkbox"
                        checked={have.has(tag.id)}
                        disabled={fromData}
                        onChange={() => toggle(tag.id)}
                      />
                      {tag.label}
                      {fromData && <span className="nav-small"> · {t.profileAuto}</span>}
                    </label>
                  );
                })}
              </div>
            </details>
          </>
        )}
      </Panel>
      {tray.length > 0 && (
        <CompareTray
          tray={tray}
          marked={manual}
          onRemove={(id) => setTray((x) => x.filter((i) => i.id !== id))}
          onClear={() => setTray([])}
        />
      )}
      {cat.data && (
        <Panel>
          <p className="nav-small" aria-live="polite">
            {t.count(Math.min(shown, list.length), list.length)}
          </p>
          {list.length === 0 && <p className="nav-small">{t.empty}</p>}
          <ul className="sc-list">
            {list.slice(0, shown).map((s) => (
              <ScenarioCard
                key={s.id}
                s={s}
                open={openId === s.id}
                onToggle={() => setOpenId(openId === s.id ? null : s.id)}
                have={have}
                tagLabel={tagLabel}
                note={categories.get(s.categoryNo)?.note ?? ""}
                categoryTitle={categories.get(s.categoryNo)?.title ?? ""}
                byId={byId}
                go={go}
                marked={manual}
                inTray={tray.some((x) => x.id === s.id)}
                onAdd={(item) => setTray((x) => addToTray(x, item))}
              />
            ))}
          </ul>
          {shown < list.length && (
            <button type="button" className="nav-secondary" onClick={() => setShown(shown + PAGE)}>
              {t.more(Math.min(PAGE, list.length - shown))}
            </button>
          )}
        </Panel>
      )}
    </>
  );
}
