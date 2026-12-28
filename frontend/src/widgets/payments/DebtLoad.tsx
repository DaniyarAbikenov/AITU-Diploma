import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { Chart } from "@/shared/ui/charts";
import { ru } from "@/shared/i18n/ru";
import { formatPercent } from "@/shared/lib/format";
import { formatDay, formatMonth } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { DayButton } from "@/entities/day";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms";
import { useWrite } from "@/shared/ui/hooks";
import { Loading } from "@/shared/ui/kit";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import type { DtiPoint as DtiMonth } from "@/shared/api/types";

const t = ru.debts;

const pill = (s: string) => (s === "ok" ? "ok" : s === "warn" ? "warn" : "off");

/** Operations counted as debt payments in a month; a wrong one can be re-typed right here. */
function DtiPayments({
  month,
  count,
  notify,
}: {
  month: string;
  count: number;
  notify: (m: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const list = useQuery({ ...q.dtiPayments(month), enabled: open });
  const fix = useWrite(
    (id: string) => api.recategorize(id, "other"),
    () => notify(ru.crud.saved),
  );
  if (!count) return null;
  return (
    <details className="nav-small" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>{t.dtiPayments(count)}</summary>
      {(list.data ?? []).map((x) => (
        <div className="nav-live-row" key={x.id}>
          <div>
            <DayButton date={x.date}>{formatDay(x.date)}</DayButton> · {x.merchant}
          </div>
          <strong>{money(x.amount)}</strong>
          <button
            className="nav-text-button"
            disabled={fix.isPending}
            onClick={() => fix.mutate(x.id)}
          >
            {t.notDebt}
          </button>
        </div>
      ))}
      <FormError error={fix.error} />
    </details>
  );
}

/** One month of the series: the figure, what it was made of and the payments behind it. */
function DtiMonthDialog({ month, onClose }: { month: DtiMonth | null; onClose: () => void }) {
  const list = useQuery({ ...q.dtiPayments(month?.month ?? ""), enabled: !!month });
  return (
    <Dialog open={!!month} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        {month && (
          <>
            <DialogHeader>
              <DialogTitle>{t.dtiMonthOf(formatMonth(month.month))}</DialogTitle>
            </DialogHeader>
            <p className="nav-large">
              {month.dti != null ? formatPercent(month.dti) : t.dtiNoValue}{" "}
              {month.level && (
                <span className={`nav-pill ${pill(month.level)}`}>{t.dtiStatus[month.level]}</span>
              )}
            </p>
            <dl className="nav-facts">
              <div>
                <dt>{t.dtiIncomeUsed}</dt>
                <dd>{money(month.income ?? 0)}</dd>
              </div>
              <div>
                <dt>{t.dtiDebtTotal}</dt>
                <dd>{money(month.debt ?? 0)}</dd>
              </div>
            </dl>
            <h3>{t.dtiPaymentsList}</h3>
            {list.data?.length ? (
              list.data.map((x) => (
                <div className="nav-live-row" key={x.id}>
                  <div>
                    {formatDay(x.date)} · {x.merchant}
                  </div>
                  <strong>{money(x.amount)}</strong>
                </div>
              ))
            ) : (
              <p className="nav-small">{list.isPending ? "…" : t.dtiNoPayments}</p>
            )}
            <p className="nav-small">{t.dtiBasis}</p>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}

/** Debt-to-income of the last measured month (services/dti), in «Платежи и доходы» next to the loans. */
export function DebtLoad({ notify }: { notify: (m: string) => void }) {
  const dti = useQuery(q.dti);
  const last = dti.data?.at(-1);
  const [picked, setPicked] = useState<DtiMonth | null>(null);
  return (
    <Panel title={t.dtiTitle}>
      {dti.isPending ? (
        <Loading rows={2} h={44} />
      ) : !last ? (
        <Missing>{t.dtiEmpty}</Missing>
      ) : (
        <>
          {last.dti != null ? (
            <p className="nav-large">
              {formatPercent(last.dti)}{" "}
              {last.level && (
                <span className={`nav-pill ${pill(last.level)}`}>{t.dtiStatus[last.level]}</span>
              )}{" "}
              {last.status === "check" && <span className="nav-pill warn">{t.dtiCheck}</span>}
            </p>
          ) : (
            <Missing>
              {last.status === "incomplete_income"
                ? t.dtiIncomplete(
                    formatMonth(last.month),
                    money(last.income ?? 0),
                    money(last.expectedIncome ?? 0),
                  )
                : t.dtiNoIncome(formatMonth(last.month))}
            </Missing>
          )}
          <p className="nav-small">
            {t.dtiBreakdown(
              formatMonth(last.month),
              money(last.debt ?? 0),
              money(last.income ?? 0),
            )}
          </p>
          {(last.extra ?? 0) > 0 && (
            <p className="nav-small">{t.dtiExtra(money(last.extra ?? 0))}</p>
          )}
          {last.status === "check" && <p className="nav-warning">{t.dtiCheckHint}</p>}
          <DtiPayments month={last.month} count={last.payments ?? 0} notify={notify} />
          <Chart
            height={170}
            onIndex={(i) => dti.data![i] && setPicked(dti.data![i])}
            label={`${t.dtiTitle}: ${dti.data!.map((d) => (d.dti == null ? "—" : formatPercent(d.dti))).join(", ")}`}
            option={(p) => ({
              grid: { left: 0, right: 0, top: 28, bottom: 4 },
              xAxis: {
                type: "category",
                data: dti.data!.map((d) => formatMonth(d.month).slice(0, 3)),
                axisLine: { show: false },
                axisTick: { show: false },
                axisLabel: { show: false },
              },
              yAxis: { type: "value", show: false },
              series: [
                {
                  type: "line",
                  data: dti.data!.map((d) => d.dti),
                  connectNulls: false,
                  symbol: "circle",
                  symbolSize: 8,
                  label: {
                    show: true,
                    position: "top",
                    color: p["muted-foreground"],
                    fontSize: 12,
                    formatter: (x: { value: number | null }) =>
                      x.value == null ? "" : formatPercent(x.value),
                  },
                  lineStyle: { color: p.primary, width: 2 },
                  itemStyle: { color: p.primary },
                  markLine: {
                    silent: true,
                    symbol: "none",
                    data: [{ yAxis: last.okBelow }, { yAxis: last.riskFrom }].filter(
                      (x) => x.yAxis != null,
                    ),
                    lineStyle: { color: p.risk, type: "dashed" },
                    label: { formatter: (x: { value: number }) => formatPercent(x.value) },
                  },
                },
              ],
            })}
          />
          <div className="nv-dti-months" role="group" aria-label={t.dtiMonthPick}>
            {dti.data!.map((d) => (
              <button key={d.month} type="button" onClick={() => setPicked(d)}>
                <span>{formatMonth(d.month).slice(0, 3)}</span>
                <small>{d.dti == null ? "—" : formatPercent(d.dti)}</small>
              </button>
            ))}
          </div>
          <DtiMonthDialog month={picked} onClose={() => setPicked(null)} />
        </>
      )}
    </Panel>
  );
}
