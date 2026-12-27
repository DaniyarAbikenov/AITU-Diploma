import { localeOf } from "@/shared/i18n/lang";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { Chart, baseAxis } from "@/shared/ui/charts";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import {
  coverageNotes,
  coverageRows,
  type CoverageKind,
  type CoverageRow,
} from "@/shared/lib/coverage";
import { Panel } from "@/shared/ui/shared";

/** Which days the statements cover (DP-23): a chart with one row per account along the days, the warnings under it. */
export function CoveragePanel({ today }: { today: string }) {
  const c = useQuery(q.coverage);
  if (!c.data?.accounts.length) return null;
  const notes = coverageNotes(c.data, formatDay);
  const warnings = notes.filter((n) => n.warn);
  const rows = coverageRows(c.data, today);
  const chart = (
    <CoverageChart rows={rows} today={today} label={notes.map((n) => n.text).join(" ")} />
  );
  return (
    <Panel anchor="coverage" title={ru.coverage.title} className="nv-coverage">
      {warnings.length ? (
        <>
          {chart}
          <div className="nav-live-list">
            {warnings.map((n) => (
              <p key={n.text} className="nav-small nav-danger">
                {n.text}
              </p>
            ))}
          </div>
          <p className="nav-small">{ru.coverage.hint}</p>
        </>
      ) : (
        // nothing to fix: one line, the chart on demand
        <details>
          <summary>{ru.coverage.allGood}</summary>
          {chart}
        </details>
      )}
    </Panel>
  );
}

const COVERAGE_KINDS: CoverageKind[] = ["covered", "gap", "quiet", "after"];

const at = (iso: string) => Date.parse(`${iso}T00:00:00`);

function CoverageChart({
  rows,
  today,
  label,
}: {
  rows: CoverageRow[];
  today: string;
  label: string;
}) {
  const names = rows.map((r) => r.name);
  const first = Math.min(...rows.flatMap((r) => r.segments.map((s) => at(s.start))));
  const color = (p: Record<string, string>, k: CoverageKind) =>
    k === "covered" ? p.primary : k === "gap" ? p.risk : k === "quiet" ? p.warn : p.border;
  return (
    <Chart
      label={`${ru.coverage.chartLabel(rows.length)}. ${label}`}
      height={64 + rows.length * 40}
      option={(p) => ({
        ...baseAxis(p),
        grid: { left: 8, right: 32, top: 22, bottom: 40, containLabel: true },
        tooltip: {
          ...baseAxis(p).tooltip,
          trigger: "item",
          confine: true,
          formatter: (x: { value: [number, number, number, string, string, number] }) =>
            `${names[x.value[0]]}<br/>${ru.coverage.span(
              ru.coverage.legend[x.value[3] as CoverageKind],
              formatDay(x.value[4].slice(0, 10)),
              formatDay(x.value[4].slice(11)),
              x.value[5],
            )}`,
        },
        legend: {
          bottom: 0,
          left: 0,
          itemWidth: 12,
          itemHeight: 12,
          textStyle: { color: p["muted-foreground"], fontFamily: "Golos Text", fontSize: 12 },
          data: COVERAGE_KINDS.filter((k) =>
            rows.some((r) => r.segments.some((s) => s.kind === k)),
          ).map((k) => ru.coverage.legend[k]),
        },
        xAxis: {
          type: "time",
          min: first,
          max: at(today) + 86_400_000,
          splitNumber: 4,
          axisLabel: {
            hideOverlap: true,
            fontSize: 11,
            formatter: (v: number) =>
              new Date(v).toLocaleDateString(localeOf(), { month: "short" }).replace(".", ""),
          },
          splitLine: { show: true, lineStyle: { color: p.border, opacity: 0.6 } },
        },
        yAxis: {
          type: "category",
          data: names,
          inverse: true,
          axisTick: { show: false },
          axisLine: { show: false },
          axisLabel: { width: 112, overflow: "truncate", fontSize: 12, color: p.foreground },
        },
        series: COVERAGE_KINDS.map((k) => ({
          type: "custom",
          name: ru.coverage.legend[k],
          itemStyle: { color: color(p, k) },
          encode: { x: [1, 2], y: 0 },
          renderItem: (
            _: unknown,
            api: {
              value: (i: number) => number;
              coord: (v: [number, number]) => [number, number];
              size: (v: [number, number]) => [number, number];
              style: () => object;
            },
          ) => {
            const row = api.value(0);
            const a = api.coord([api.value(1), row]),
              b = api.coord([api.value(2), row]);
            const h = Math.min(18, api.size([0, 1])[1] * 0.55);
            return {
              type: "rect",
              shape: { x: a[0], y: a[1] - h / 2, width: Math.max(2, b[0] - a[0]), height: h, r: 3 },
              style: api.style(),
            };
          },
          data: rows.flatMap((r, i) =>
            r.segments
              .filter((s) => s.kind === k)
              .map((s) => [
                i,
                at(s.start),
                at(s.end) + 86_400_000,
                k,
                `${s.start}/${s.end}`,
                s.days,
              ]),
          ),
          markLine:
            k === "covered"
              ? {
                  silent: true,
                  symbol: "none",
                  label: {
                    // the category axis is inverted: the start of the line is the top of the plot
                    position: "start",
                    formatter: ru.coverage.today,
                    fontSize: 11,
                    color: p["muted-foreground"],
                  },
                  lineStyle: { color: p.foreground, type: "dashed", width: 1 },
                  data: [{ xAxis: at(today) }],
                }
              : undefined,
        })),
      })}
    />
  );
}
