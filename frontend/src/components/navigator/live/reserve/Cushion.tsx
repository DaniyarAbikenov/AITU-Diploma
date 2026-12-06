import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { ru } from "@/i18n/ru";
import { NumberRef } from "../../explain/NumberRef";
import { Panel, Progress } from "../../shared";
import { Missing } from "../common";
import type { LiveProps } from "../types";

const t = ru.reserve.cushion;
const months = ru.reserve.months;

/** The headline: how many months the user lives with no income, with property counted the way it really sells. */
export function Cushion({ go }: Pick<LiveProps, "go">) {
  const { data: c, isPending, error } = useQuery(q.cushion);
  if (isPending)
    return (
      <Panel title={t.title}>
        <p className="nav-small">{ru.common.loading}</p>
      </Panel>
    );
  if (error || !c)
    return (
      <Panel title={t.title}>
        <p className="nav-error" role="alert">
          {error?.message ?? ru.common.loadError}
        </p>
      </Panel>
    );
  const missing = c.missing.includes("cash") ? t.noCash : c.missing.length ? t.noExpenses : null;
  if (missing || c.monthsWithAssets === null || c.margin === null || c.level === null)
    return (
      <Panel title={t.title}>
        <p className="nav-small">{t.lead}</p>
        <Missing
          action={c.missing.includes("cash") ? t.fix : t.fixExpenses}
          onAction={() => go(c.missing.includes("cash") ? "profile" : "payments")}
        >
          {missing}
        </Missing>
      </Panel>
    );
  const pct = (100 * c.monthsWithAssets) / c.targetMonths;
  return (
    <Panel title={t.title}>
      <p className="nav-small">{t.lead}</p>
      <p className="rs-big">
        <NumberRef id="cushion_months">{months(c.monthsWithAssets)}</NumberRef>{" "}
        <span
          className={`nav-pill ${c.level === "ok" ? "ok" : c.level === "warn" ? "warn" : "off"}`}
        >
          {t.level[c.level]}
        </span>
      </p>
      <Progress value={pct} label={t.progress} />
      <div className="rs-meta">
        <span>{t.target(months(c.targetMonths))}</span>
        <span>
          {c.margin >= 0 ? t.above(months(c.margin)) : t.below(months(Math.abs(c.margin)))}
        </span>
        {c.assets.length > 0 && <span>{t.onlyCash(months(c.monthsCash ?? 0))}</span>}
        {c.monthsWithAssets >= c.capMonths && <span>{t.cap(c.capMonths)}</span>}
      </div>
      {c.assets.length > 0 && <p className="nav-small">{t.assetsLate}</p>}
      {c.status === "temporary" && c.assets.length > 0 && (
        <p className="nav-small">{ru.reserve.temporary}</p>
      )}
    </Panel>
  );
}
