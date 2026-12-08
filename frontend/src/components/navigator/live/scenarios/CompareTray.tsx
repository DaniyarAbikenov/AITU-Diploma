import { useMutation } from "@tanstack/react-query";
import { api } from "@/api/client";
import { formatPercent } from "@/lib/format";
import { ru } from "@/i18n/ru";
import { money } from "../../model";
import { Panel } from "../../shared";
import { Disclaimers } from "./ScenarioCard";
import { compareRows, isWorse, type CompareRow, type TrayItem } from "./compare";

const t = ru.scenarios;
const months = ru.reserve.months;

function cell(row: CompareRow, v: number | null) {
  if (v === null) return row.key === "runway" ? t.beyond : "—";
  if (row.key === "probability") return formatPercent(v);
  if (row.key === "limit") return money(v);
  return months(v);
}
const LABEL = {
  cushion: t.rowCushion,
  runway: t.rowRunway,
  probability: t.rowProbability,
  limit: t.rowLimit,
} as const;

/** The chosen scenarios with their own numbers; «compare» shows each one and all together against the base. */
export function CompareTray({
  tray,
  marked,
  onRemove,
  onClear,
}: {
  tray: TrayItem[];
  marked: string[];
  onRemove: (id: string) => void;
  onClear: () => void;
}) {
  const cmp = useMutation({
    mutationFn: () =>
      api.scenarioCompare(
        tray.map((i) => ({ id: i.id, ...i.req })),
        marked,
      ),
  });
  const rows = cmp.data ? compareRows(cmp.data) : [];
  return (
    <Panel title={t.compareTitle}>
      <p className="nav-small">{t.compareLead}</p>
      <ul className="sc-tray">
        {tray.map((i) => (
          <li key={i.id} className="sc-chip">
            {i.title}
            <button
              type="button"
              className="nav-text-button"
              aria-label={t.compareRemove(i.title)}
              onClick={() => onRemove(i.id)}
            >
              ×
            </button>
          </li>
        ))}
      </ul>
      {tray.length < 2 && <p className="nav-small">{t.compareNeedTwo}</p>}
      <div className="sc-actions">
        <button
          type="button"
          className="nav-primary"
          disabled={tray.length < 2 || cmp.isPending}
          onClick={() => cmp.mutate()}
        >
          {cmp.isPending ? t.running : t.compareRun}
        </button>
        <button type="button" className="nav-secondary" onClick={onClear}>
          {t.compareClear}
        </button>
      </div>
      {cmp.isError && (
        <p className="nav-error" role="alert">
          {cmp.error.message}
        </p>
      )}
      {cmp.data && (
        <section aria-live="polite">
          <div className="sc-table-wrap">
            <div className="nv-scroll">
              <table className="rs-table">
                <thead>
                  <tr>
                    <th scope="col" />
                    <th scope="col" className="rs-num">
                      {t.base}
                    </th>
                    {cmp.data.items.map((i) => (
                      <th key={i.id} scope="col" className="rs-num">
                        {i.title}
                      </th>
                    ))}
                    <th scope="col" className="rs-num">
                      {t.together}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.key}>
                      <th scope="row">{LABEL[r.key]}</th>
                      <td className="rs-num">{cell(r, r.base)}</td>
                      {r.values.map((v, k) => (
                        <td
                          key={cmp.data.items[k].id}
                          className={`rs-num ${isWorse(r, v) ? "rs-risk" : ""}`}
                        >
                          {cell(r, v)}
                        </td>
                      ))}
                      <td className={`rs-num ${isWorse(r, r.together) ? "rs-risk" : ""}`}>
                        {cell(r, r.together)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <ul className="rs-list nav-small">
            {cmp.data.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
          {cmp.data.scenarios.map((x) => (
            <Disclaimers key={x.id} s={x} />
          ))}
          <p className="nav-small">{t.resultNote}</p>
        </section>
      )}
    </Panel>
  );
}
