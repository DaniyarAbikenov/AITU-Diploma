import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import type { CustomReport } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatMoney, formatMoneyShort } from "@/shared/lib/format";
import { presetPeriod, type Period } from "@/shared/lib/period";
import { Chart } from "@/shared/ui/charts";
import { PeriodInput } from "@/shared/ui/PeriodInput";
import { Loading } from "@/shared/ui/kit";
import { MoneyInput } from "@/shared/ui/money-input";
import { dayWords } from "@/shared/lib/notifications";
import { reportCsv, bucketLabel, reportTitle } from "./words";
import "./report.css";

const t = ru.customReport;
type Measure = CustomReport["measure"];
type Group = CustomReport["group"];
type Split = CustomReport["split"];
type Shape = "bars" | "line" | "share";

function Pick<V extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: V;
  options: [V, string][];
  onChange: (v: V) => void;
}) {
  return (
    <div className="rp-row">
      <span className="rp-label">{label}</span>
      <div className="rp-seg" role="group" aria-label={label}>
        {options.map(([v, name]) => (
          <button key={v} type="button" aria-pressed={value === v} onClick={() => onChange(v)}>
            {name}
          </button>
        ))}
      </div>
    </div>
  );
}

/** «Свой отчёт»: the person picks the period, what to count, how to group and split; the server counts, this shows. */
export function ReportBuilder({ today }: { today: string }) {
  const [period, setPeriod] = useState<Period>(() => presetPeriod("last90", today, true));
  const [measure, setMeasure] = useState<Measure>("expense");
  const [group, setGroup] = useState<Group>("category");
  const [split, setSplit] = useState<Split>("month");
  const [shape, setShape] = useState<Shape>("bars");
  const [withoutNeeds, setWithoutNeeds] = useState(false);
  const [accountId, setAccountId] = useState("");
  const [minAmount, setMinAmount] = useState("");
  const accounts = useQuery(q.accounts).data ?? [];
  const query = useQuery(
    q.customReport({
      ...period,
      measure,
      group,
      split,
      withoutNeeds,
      accountId,
      minAmount: Number(minAmount) || 0,
    }),
  );
  const d = query.data;
  const unit = measure === "count" ? "" : " ₸";
  const fmt = (v: number) => (measure === "count" ? String(v) : formatMoney(v));

  return (
    <div className="rp">
      <PeriodInput
        value={period}
        onChange={setPeriod}
        max={today}
        past
        today={today}
        maxDays={366}
        presets={["thisMonth", "prevMonth", "last30", "last90"]}
      />
      <Pick
        label={t.measure}
        value={measure}
        onChange={setMeasure}
        options={[
          ["expense", t.expense],
          ["income", t.income],
          ["count", t.count],
        ]}
      />
      <Pick
        label={t.group}
        value={group}
        onChange={setGroup}
        options={[
          ["category", t.byCategory],
          ["merchant", t.byMerchant],
          ["account", t.byAccount],
        ]}
      />
      <Pick
        label={t.split}
        value={split}
        onChange={setSplit}
        options={[
          ["month", t.byMonth],
          ["week", t.byWeek],
        ]}
      />
      <div className="rp-row">
        <label className="rp-label" htmlFor="rp-account">
          {t.account}
        </label>
        <select id="rp-account" value={accountId} onChange={(e) => setAccountId(e.target.value)}>
          <option value="">{t.allAccounts}</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </div>
      <div className="rp-row">
        <label className="rp-label" htmlFor="rp-min">
          {t.minAmount}
        </label>
        <MoneyInput id="rp-min" value={minAmount} onValueChange={setMinAmount} placeholder="0" />
      </div>
      {measure !== "income" && (
        <label className="rp-check">
          <input
            type="checkbox"
            checked={withoutNeeds}
            onChange={(e) => setWithoutNeeds(e.target.checked)}
          />
          {t.withoutNeeds}
        </label>
      )}
      {query.isPending && <Loading />}
      {query.isError && <p className="nav-small">{t.failed}</p>}
      {d && (
        <section className="rp-card" aria-live="polite">
          <h3>{reportTitle(d)}</h3>
          <p className="nav-small">
            {t.basis(dayWords(d.from), dayWords(d.to), split === "month")}
          </p>
          {d.rows.length === 0 ? (
            <p className="nav-small">{t.empty}</p>
          ) : (
            <>
              <Pick
                label={t.shape}
                value={shape}
                onChange={setShape}
                options={[
                  ["bars", t.bars],
                  ["line", t.line],
                  ["share", t.share],
                ]}
              />
              <Chart
                label={reportTitle(d)}
                height={260}
                option={(p) =>
                  shape === "share"
                    ? {
                        tooltip: { trigger: "item", valueFormatter: (v: number) => fmt(v) + unit },
                        legend: {
                          type: "scroll",
                          bottom: 0,
                          textStyle: { color: p["muted-foreground"] },
                        },
                        series: [
                          {
                            type: "pie",
                            radius: ["40%", "70%"],
                            data: d.rows.map((r) => ({ name: r.name, value: r.total })),
                          },
                        ],
                      }
                    : {
                        tooltip: { trigger: "axis", valueFormatter: (v: number) => fmt(v) + unit },
                        legend: {
                          type: "scroll",
                          bottom: 0,
                          textStyle: { color: p["muted-foreground"] },
                        },
                        grid: { left: 60, right: 12, top: 12, bottom: 64 },
                        xAxis: {
                          type: "category",
                          data: d.buckets.map((b) => bucketLabel(b, split)),
                          axisLabel: { color: p["muted-foreground"] },
                        },
                        yAxis: {
                          type: "value",
                          axisLabel: {
                            color: p["muted-foreground"],
                            formatter: (v: number) =>
                              measure === "count" ? String(v) : formatMoneyShort(v),
                          },
                          splitLine: { lineStyle: { color: p.border } },
                        },
                        series: d.rows.map((r) => ({
                          name: r.name,
                          type: shape === "line" ? "line" : "bar",
                          stack: shape === "bars" ? "all" : undefined,
                          data: r.values,
                        })),
                      }
                }
              />
              <div className="rp-scroll">
                <table className="rp-table">
                  <thead>
                    <tr>
                      <th scope="col">{t.name}</th>
                      {d.buckets.map((b) => (
                        <th key={b} scope="col">
                          {bucketLabel(b, split)}
                        </th>
                      ))}
                      <th scope="col">{t.total}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.rows.map((r) => (
                      <tr key={r.key}>
                        <th scope="row">{r.name}</th>
                        {r.values.map((v, i) => (
                          <td key={i}>{fmt(v)}</td>
                        ))}
                        <td>{fmt(r.total)}</td>
                      </tr>
                    ))}
                    <tr className="rp-total">
                      <th scope="row">{t.all}</th>
                      {d.totals.map((v, i) => (
                        <td key={i}>{fmt(v)}</td>
                      ))}
                      <td>{fmt(d.total)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <button
                type="button"
                className="nav-secondary"
                onClick={() => {
                  const url = URL.createObjectURL(
                    new Blob([reportCsv(d)], { type: "text/csv;charset=utf-8" }),
                  );
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = `report-${d.from}_${d.to}.csv`;
                  a.click();
                  URL.revokeObjectURL(url);
                }}
              >
                {t.csv}
              </button>
              <p className="nav-small">{t.note}</p>
            </>
          )}
        </section>
      )}
    </div>
  );
}
