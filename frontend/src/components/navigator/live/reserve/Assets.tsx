import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { money } from "../../model";
import { NumberRef } from "../../explain/NumberRef";
import { Panel } from "../../shared";
import type { LiveProps } from "../types";

const t = ru.reserve.assets;
const months = ru.reserve.months;

/**
 * How fast and at what price each item of property really sells, and what else could be done with it. The items
 * themselves are added and changed in the property panel of the profile (AssetsPanel); this view only reads them.
 */
export function Assets({ go }: Pick<LiveProps, "go">) {
  const opt = useQuery(q.assetOptions);
  const rows = opt.data?.assets ?? [];
  return (
    <Panel title={t.title}>
      <p className="nav-small">{t.lead}</p>
      {opt.isError && (
        <p className="nav-error" role="alert">
          {opt.error.message}
        </p>
      )}
      {opt.data && rows.length === 0 && (
        <p className="nav-small">
          {t.empty}{" "}
          <button className="nav-text-button" onClick={() => go("profile", { section: "finance", focus: "assets" })}>
            {t.add}
          </button>
        </p>
      )}
      {rows.map((row) => (
        <article className="rs-asset" key={row.id} aria-label={row.name}>
          <strong>{row.name}</strong> · {row.typeLabel}
          <p className="nav-small">
            {money(row.value)}, {t.valued(formatDate(row.valuedOn, true))}
            {row.encumbrance > 0 && `, ${t.encumbered(money(row.encumbrance))}`}{" "}
            {row.stale && <span className="nav-pill warn">{t.stale}</span>}
          </p>
          <p className="nav-small">
            <NumberRef id="asset_net" refId={row.id}>
              {t.net(money(row.net))}
            </NumberRef>
            {" · "}
            {t.sale(
              `${row.daysMin}–${row.daysMax}`,
              `${row.discountPctMin}–${row.discountPctMax}%`,
            )}
          </p>
          {row.variants.length > 0 && (
            <details>
              <summary>{t.variants}</summary>
              {row.variants.map((v) => (
                <div className="rs-variant" key={v.id}>
                  <h4>{v.title}</h4>
                  <p className="nav-small">
                    {v.oneOff && t.oneOff(money(v.oneOff.low), money(v.oneOff.high))}
                    {v.monthly && t.monthly(money(v.monthly.low), money(v.monthly.high))}
                    {v.cushionMonthsAfter !== null && ` · ${t.after(months(v.cushionMonthsAfter))}`}
                  </p>
                  <p className="nav-small">{t.assumptions}:</p>
                  <ul className="rs-list">
                    {v.assumptions.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                  <p className="nav-small">{t.check}:</p>
                  <ul className="rs-list">
                    {v.check.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                </div>
              ))}
            </details>
          )}
        </article>
      ))}
      {opt.data?.notes.map((n) => (
        <p className="nav-small" key={n}>
          {n}
        </p>
      ))}
      {opt.data?.status === "temporary" && <p className="nav-small">{ru.reserve.temporary}</p>}
    </Panel>
  );
}
