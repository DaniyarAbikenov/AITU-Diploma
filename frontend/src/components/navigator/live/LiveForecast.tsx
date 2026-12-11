import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import type { PlanSummary } from "@/api/types";
import { initialPace, summaryText, type Pace } from "@/lib/plan-summary";
import { Chart, FanChart } from "@/components/charts";
import { EstimateNote } from "@/components/kit";
import { ru } from "@/i18n/ru";
import { formatPercent } from "@/lib/format";
import { formatDay, formatMonth } from "@/lib/navigator-live";
import { money } from "../model";
import { DayButton } from "../screens/DayButton";
import { useOpenDay } from "../screens/day-context";
import { Panel } from "../shared";
import { Missing, Preliminary } from "./common";
import { Ideas } from "./Ideas";
import type { LiveProps } from "./types";

const t = ru.live.forecast;
const pill = (s: string) => (s === "ok" ? "ok" : s === "warn" ? "warn" : "off");
/** Forecast and decisions: the summary in words, the balance fan with the day it goes below zero, risk days, and «Проверить идею». */
export function LiveForecast({ snap, go, today }: LiveProps) {
  const ready = snap.usable.length > 0;
  if (!ready)
    return (
      <Panel title={t.title}>
        <Missing
          action={ru.live.home.noAccountsAction}
          onAction={() => go("profile", { section: "finance", focus: "accounts" })}
        >
          {t.empty}
        </Missing>
      </Panel>
    );
  return (
    <>
      <Balance />
      <Ideas today={today} />
      <Resilience />
    </>
  );
}

function Balance() {
  const [days, setDays] = useState(90);
  const openDay = useOpenDay();
  const fc = useQuery(q.balance(days));
  const d = fc.data;
  const [pace, setPace] = useState<Pace | null>(null);
  const shown: Pace = d?.history ? (pace ?? initialPace(d.summary)) : "plan";
  const points = shown === "fact" && d?.history ? d.history : (d?.days ?? []);
  const risk = (shown === "fact" ? d?.historyRiskDays : d?.riskDays) ?? [];
  const outcome = shown === "fact" ? d?.summary?.fact : d?.summary?.plan;
  return (
    <>
      <Panel
        title={t.balanceTitle(days)}
        action={
          <div className="nav-mode-switch" role="group" aria-label={t.horizon}>
            {[30, 60, 90].map((n) => (
              <button
                key={n}
                type="button"
                className={days === n ? "active" : ""}
                aria-pressed={days === n}
                onClick={() => setDays(n)}
              >
                {t.days(n)}
              </button>
            ))}
          </div>
        }
      >
        {fc.isPending ? (
          <p className="nav-small">{ru.common.loading}</p>
        ) : fc.isError ? (
          <p className="nav-error" role="alert">
            {fc.error.message}
          </p>
        ) : !d?.days.length ? (
          <Missing>{t.empty}</Missing>
        ) : (
          <>
            <Preliminary />
            {d.summary && <Summary s={d.summary} />}
            {d.shortHistory && (
              <p className="nav-small">
                <span className="nav-pill warn">{t.shortHistoryPill}</span>{" "}
                {t.shortHistory(d.historyDays ?? 0)}
              </p>
            )}
            {d.history && (
              <div className="nav-mode-switch" role="group" aria-label={t.paceLabel}>
                {(["fact", "plan"] as const).map((p) => (
                  <button
                    key={p}
                    type="button"
                    className={shown === p ? "active" : ""}
                    aria-pressed={shown === p}
                    onClick={() => setPace(p)}
                  >
                    {p === "fact"
                      ? t.paceFact(money(d.historyDaily ?? 0))
                      : t.pacePlan(money(d.dailySpend ?? 0))}
                  </button>
                ))}
              </div>
            )}
            <FanChart
              points={points}
              riskDates={risk.map((r) => r.date)}
              payments={d.payments}
              onDay={openDay}
              height={300}
              dip={outcome?.firstNegative}
            />
            <p className="nav-small">{t.legend}</p>
            {!!d.uncoveredMonthly && (
              <p className="nav-small">{t.uncovered(money(d.uncoveredMonthly))}</p>
            )}
            {d.quality && !d.shortHistory && d.quality.intervalCoverage["30"] != null && (
              <p className="nav-small">
                {t.quality(
                  formatPercent(d.quality.wape30),
                  formatPercent(d.quality.baselineWape30),
                  formatPercent(d.quality.intervalCoverage["30"]),
                )}
              </p>
            )}
            <EstimateNote asOf={d.as_of} model={d.model_version} />
          </>
        )}
      </Panel>
      {d && (
        <div className="nav-profile-grid">
          <Panel title={t.riskTitle}>
            {!risk.length ? (
              <p className="nav-small">{t.riskEmpty}</p>
            ) : (
              <div className="nav-live-list">
                {risk.map((r) => (
                  <div key={r.date}>
                    <span className={`nav-pill ${r.pBelowZero > 0.2 ? "off" : "warn"}`}>
                      <DayButton date={r.date}>{formatDay(r.date)}</DayButton>
                    </span>
                    <p>{r.reason}</p>
                    <p className="nav-small">{t.riskLine(formatPercent(r.pBelowZero))}</p>
                  </div>
                ))}
              </div>
            )}
          </Panel>
          <Panel title={t.paymentsTitle}>
            {d.payments.map((p, i) => (
              <div className="nav-account" key={i}>
                <span>
                  <DayButton date={p.date}>{formatDay(p.date)}</DayButton> · {p.name}
                  {p.confirmed === false && <span className="nav-small"> · {t.unconfirmed}</span>}
                </span>
                <strong>{money(-p.amount)}</strong>
              </div>
            ))}
          </Panel>
        </div>
      )}
    </>
  );
}

const fmt = { money, day: formatDay, percent: (v: number) => formatPercent(v) };

/** The forecast in a few connected sentences: when the money runs out, why, and what would help. */
function Summary({ s }: { s: PlanSummary }) {
  const text = summaryText(s, fmt);
  return (
    <div className="nav-plan-summary" aria-label={t.summaryTitle}>
      <p>{text.lead.join(" ")}</p>
      {text.fixes && (
        <p>
          <strong>{text.fixes}</strong>
        </p>
      )}
      {!!text.footer.length && <p className="nav-small">{text.footer.join(" ")}</p>}
    </div>
  );
}

/** The resilience index and what it is made of (engine/resilience on the same forecast). */
function Resilience() {
  const r = useQuery(q.resilience);
  const h = useQuery(q.resilienceHistory);
  const d = r.data;
  return (
    <Panel title={t.resilienceTitle} action={<Preliminary />}>
      {r.isPending ? (
        <p className="nav-small">{ru.common.loading}</p>
      ) : r.isError || !d ? (
        <p className="nav-error" role="alert">
          {r.error?.message}
        </p>
      ) : (
        <>
          <div className="nav-formula">
            <div>
              <span>{t.score}</span>
              <strong>{d.score} / 100</strong>
            </div>
            <div>
              <span>{t.pShortfall}</span>
              <strong>{formatPercent(d.pShortfall)}</strong>
            </div>
            <div>
              <span>{t.runway}</span>
              <strong>{t.runwayValue(d.runwayMonths)}</strong>
            </div>
          </div>
          <div className="nav-live-list">
            {d.components.map((c) => (
              <div className="nav-live-row" key={c.key}>
                <div>
                  <strong>{c.name}</strong>{" "}
                  <span className={`nav-pill ${pill(c.status)}`}>{c.value}</span>
                  <p className="nav-small">{c.explain}</p>
                </div>
                <p className="nav-small">→ {c.action}</p>
              </div>
            ))}
          </div>
          {h.data && h.data.length > 1 && (
            <>
              <h3>{t.historyTitle}</h3>
              <Chart
                height={200}
                label={`${t.historyTitle}: ${h.data.map((x) => x.score).join(", ")}`}
                option={(p) => ({
                  grid: { left: 30, right: 10, top: 10, bottom: 24 },
                  tooltip: { trigger: "axis" },
                  xAxis: {
                    type: "category",
                    data: h.data!.map((x) => formatMonth(x.month).slice(0, 3)),
                  },
                  yAxis: { type: "value", min: 0, max: 100 },
                  series: [
                    {
                      type: "line",
                      data: h.data!.map((x) => x.score),
                      smooth: true,
                      lineStyle: { color: p.primary, width: 2.5 },
                      itemStyle: { color: p.primary },
                    },
                  ],
                })}
              />
            </>
          )}
          <EstimateNote asOf={d.as_of} model={d.model_version} />
        </>
      )}
    </Panel>
  );
}
