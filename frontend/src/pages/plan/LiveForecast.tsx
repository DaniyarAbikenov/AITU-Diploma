import { anchorId } from "@/shared/lib/nav-target";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import type { PlanSummary } from "@/shared/api/types";
import { outcomes, type Outcomes } from "@/shared/lib/outcomes";
import { initialPace, summaryText, type Pace } from "@/shared/lib/plan-summary";
import { Chart, FanChart } from "@/shared/ui/charts";
import { EstimateNote, Loading } from "@/shared/ui/kit";
import { ru } from "@/shared/i18n/ru";
import { useFeature } from "@/shared/lib/features";
import { formatPercent } from "@/shared/lib/format";
import { formatDay, formatMonth } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { NumberRef } from "@/entities/explain";
import { DayButton } from "@/entities/day";
import { useOpenDay } from "@/entities/day";
import { Panel } from "@/shared/ui/shared";
import { PeriodInput } from "@/shared/ui/PeriodInput";
import { shiftDay } from "@/shared/lib/date-input";
import { Missing } from "@/shared/ui/common";
import { Compare } from "@/features/compare";
import { ConfirmIncomeHint } from "@/features/income";
import type { LiveProps } from "@/shared/model/types";

const t = ru.live.forecast;
const pill = (s: string) => (s === "ok" ? "ok" : s === "warn" ? "warn" : "off");
/** Forecast and decisions: the summary in words, the balance fan with the day it goes below zero, risk days, and «Сравнить два варианта». */
export function LiveForecast({ snap, go, today, incomes, notify }: LiveProps) {
  const ready = snap.usable.length > 0;
  const comparing = useFeature("compare");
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
    <div className="nv-forecast-page">
      <Balance incomes={incomes} today={today} notify={notify} />
      {comparing && <Compare today={today} incomes={incomes} />}
      <Resilience />
    </div>
  );
}

function Balance({ incomes, today, notify }: Pick<LiveProps, "incomes" | "today" | "notify">) {
  const [to, setTo] = useState(() => shiftDay(today, 90));
  const days = Math.round((Date.parse(to) - Date.parse(today)) / 86_400_000);
  const openDay = useOpenDay();
  const fc = useQuery(q.balanceTo(to, days));
  const d = fc.data;
  const payout = useQuery(q.moneyPlan).data?.plan;
  const futures = outcomes(d, payout);
  const [pace, setPace] = useState<Pace | null>(null);
  const shown: Pace = d?.history ? (pace ?? initialPace(d.summary)) : "plan";
  const points = shown === "fact" && d?.history ? d.history : (d?.days ?? []);
  const risk = (shown === "fact" ? d?.historyRiskDays : d?.riskDays) ?? [];
  const outcome = shown === "fact" ? d?.summary?.fact : d?.summary?.plan;
  return (
    <>
      <Panel title={t.balanceTitle(days)}>
        <PeriodInput
          value={{ from: today, to }}
          onChange={(p) => setTo(p.to)}
          min={shiftDay(today, 7)}
          max={shiftDay(today, 180)}
          fixedFrom
          presets={["thisMonth", "nextMonth", "days30", "days90"]}
          today={today}
          label={t.horizon}
        />
        {fc.isPending ? (
          <Loading rows={2} h={44} />
        ) : fc.isError ? (
          <p className="nav-error" role="alert">
            {fc.error.message}
          </p>
        ) : !d?.days.length ? (
          <Missing>{t.empty}</Missing>
        ) : (
          <>
            <ConfirmIncomeHint incomes={incomes} asOf={today} notify={notify} />
            {d.summary && <Summary s={d.summary} />}
            {futures && <Futures o={futures} />}
            {d.probabilistic === false && (
              <p className="nav-small">{t.needHistory(d.historyDays ?? 0, d.needDays ?? 90)}</p>
            )}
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
            {d.macro && (
              <p className="nav-small">
                <NumberRef id="forecast_macro">{ru.forecastMacro.inForecast}</NumberRef>
              </p>
            )}
            <EstimateNote asOf={d.as_of} />
          </>
        )}
      </Panel>
      {risk.length > 0 && (
        <Panel title={t.riskTitle}>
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
        </Panel>
      )}
      {!!d?.payments.length && <ForecastPayments payments={d.payments} />}
    </>
  );
}

const PAYMENTS_SHOWN = 8;
type ForecastPayment = { date: string; name: string; amount: number; confirmed?: boolean };

/** The payments the forecast counts: the main content of its card, so it is open, capped at a few rows. */
function ForecastPayments({ payments }: { payments: ForecastPayment[] }) {
  const [all, setAll] = useState(false);
  const rows = all ? payments : payments.slice(0, PAYMENTS_SHOWN);
  return (
    <Panel title={t.paymentsTitle(payments.length)} className="nv-forecast-payments">
      {rows.map((p, i) => (
        <div className="nav-account" key={`${p.date}-${p.name}-${i}`}>
          <span>
            <DayButton date={p.date}>{formatDay(p.date)}</DayButton> · {p.name}
            {p.confirmed === false && <span className="nav-small"> · {t.unconfirmed}</span>}
          </span>
          <strong>{money(-p.amount)}</strong>
        </div>
      ))}
      {payments.length > PAYMENTS_SHOWN && (
        <button type="button" className="nav-text-button" onClick={() => setAll((v) => !v)}>
          {all ? t.paymentsLess : t.paymentsAll(payments.length)}
        </button>
      )}
    </Panel>
  );
}

const fmt = { money, day: formatDay, percent: (v: number) => formatPercent(v) };

/** The forecast in a few connected sentences: when the money runs out, why, and what would help. */
function Summary({ s }: { s: PlanSummary }) {
  const text = summaryText(s, fmt);
  return (
    <div className="nav-plan-summary" aria-label={t.summaryTitle} id={anchorId("forecast-summary")}>
      {text.lead.map((line) => (
        <p key={line}>{line}</p>
      ))}
      {text.fixes && (
        <p>
          <strong>{text.fixes}</strong>
        </p>
      )}
    </div>
  );
}

/** The most likely ends of the period in plain words, from the same futures as the chart. */
function Futures({ o }: { o: Outcomes }) {
  const w = t.outcomes;
  const say = (n: number) => (n < 0 ? w.short(money(-n)) : w.left(money(n)));
  const likely =
    o.from >= 0
      ? w.likelyLeft(money(o.from), money(o.to))
      : o.to < 0
        ? w.likelyShort(money(-o.to), money(-o.from))
        : w.likelyBoth(money(-o.from), money(o.to));
  return (
    <div className="nav-plan-summary" aria-label={w.title(formatDay(o.until))}>
      <h3>{w.title(formatDay(o.until))}</h3>
      <p>
        <strong>{w.verdict[o.verdict]}</strong>
      </p>
      <p>{likely}</p>
      <p>{w.bad(say(o.bad))}</p>
      <p>{w.good(say(o.good))}</p>
      <p className="nav-small">{w.note(o.historyDays)}</p>
    </div>
  );
}

/** The resilience index and what it is made of (engine/resilience on the same forecast). */
function Resilience() {
  const r = useQuery(q.resilience);
  const h = useQuery(q.resilienceHistory);
  const d = r.data;
  return (
    <Panel title={t.resilienceTitle}>
      {r.isPending ? (
        <Loading rows={2} h={44} />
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
            {d.pShortfall != null && (
              <div>
                <span>{t.pShortfall}</span>
                <strong>{formatPercent(d.pShortfall)}</strong>
              </div>
            )}
          </div>
          <details>
            <summary>{t.parts}</summary>
            <div className="nav-live-list">
              {d.components.map((c) => (
                <div className="nav-live-row" key={c.key}>
                  <div>
                    <strong>{c.name}</strong>{" "}
                    <span className={`nav-pill ${pill(c.status)}`}>{c.value}</span>
                    <p className="nav-small">{c.explain}</p>
                  </div>
                  {c.status !== "ok" && <p className="nav-small">→ {c.action}</p>}
                </div>
              ))}
            </div>
          </details>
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
          <EstimateNote asOf={d.as_of} />
        </>
      )}
    </Panel>
  );
}
