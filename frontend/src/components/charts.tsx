import { lazy, Suspense, useEffect, useRef, useState } from "react";
import type { ECharts, EChartsOption } from "echarts";
import { Skeleton } from "@/components/ui/skeleton";
import type { BalancePoint } from "@/api/types";
import { formatDayShort, formatMoneyShort } from "@/lib/format";

// echarts touches the DOM: load it only in the browser.
const ReactECharts = lazy(() => import("echarts-for-react"));

/** Chart colors: read the design tokens and convert to rgb through the browser so canvas understands them. */
export function useChartPalette(scope = ".navigator") {
  const [p, setP] = useState<Record<string, string> | null>(null);
  useEffect(() => {
    const resolve = () => {
      const el = document.createElement("div");
      (scope ? (document.querySelector(scope) ?? document.body) : document.body).appendChild(el);
      const get = (v: string) => {
        el.style.color = `var(${v})`;
        return getComputedStyle(el).color;
      };
      const toRgb = (c: string) => {
        const cv = document.createElement("canvas");
        cv.width = cv.height = 1;
        const ctx = cv.getContext("2d")!;
        ctx.fillStyle = c;
        ctx.fillRect(0, 0, 1, 1);
        const d = ctx.getImageData(0, 0, 1, 1).data;
        return `rgb(${d[0]},${d[1]},${d[2]})`;
      };
      const keys = [
        "--primary",
        "--accent",
        "--ok",
        "--warn",
        "--risk",
        "--muted-foreground",
        "--border",
        "--foreground",
        "--card",
        "--chart-5",
      ];
      const out: Record<string, string> = {};
      keys.forEach((k) => (out[k.slice(2)] = toRgb(get(k))));
      el.remove();
      setP(out);
    };
    resolve();
    const mo = new MutationObserver(resolve);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => mo.disconnect();
  }, [scope]);
  return p;
}
export const alpha = (rgb: string, a: number) =>
  rgb.replace("rgb(", "rgba(").replace(")", `,${a})`);

export function Chart({
  option,
  height = 280,
  label,
  paletteScope,
  onIndex,
}: {
  option: (p: Record<string, string>) => object;
  height?: number;
  label: string;
  paletteScope?: string;
  /** A click anywhere in the plot, with the index of the nearest category. */
  onIndex?: (i: number) => void;
}) {
  const p = useChartPalette(paletteScope);
  // the chart keeps its first handler, so the handler reads the current one from here
  const click = useRef(onIndex);
  useEffect(() => {
    click.current = onIndex;
  });
  const ready = (chart: ECharts) =>
    chart.getZr().on("click", (e) => {
      const at = [e.offsetX, e.offsetY];
      if (!click.current || !chart.containPixel("grid", at)) return;
      const i = Math.round(chart.convertFromPixel({ xAxisIndex: 0, yAxisIndex: 0 }, at)[0]);
      click.current(i);
    });
  if (!p) return <Skeleton style={{ height }} className="w-full" />;
  return (
    <figure role="img" aria-label={label}>
      <Suspense fallback={<Skeleton style={{ height }} className="w-full" />}>
        <ReactECharts
          option={
            {
              color: [p.primary, p["muted-foreground"], p.accent, p.risk],
              ...option(p),
            } as EChartsOption
          }
          style={{ height }}
          notMerge
          opts={{ renderer: "svg" }}
          onChartReady={ready}
        />
      </Suspense>
    </figure>
  );
}

export function baseAxis(p: Record<string, string>) {
  return {
    grid: { left: 8, right: 12, top: 16, bottom: 8, containLabel: true },
    textStyle: { fontFamily: "Onest", color: p["muted-foreground"] },
    tooltip: {
      trigger: "axis" as const,
      backgroundColor: p.card,
      borderColor: p.border,
      textStyle: { color: p.foreground, fontFamily: "Onest" },
    },
  };
}

/** Fan chart: 80% band (p10–p90), 50% band (p25–p75), median line, optional risk markers. */
export function fanSeries(
  points: BalancePoint[],
  color: string,
  name: string,
  p: Record<string, string>,
  riskDates: string[] = [],
) {
  const lo = points.map((d) => d.p10),
    b80 = points.map((d) => d.p90 - d.p10);
  const lo50 = points.map((d) => d.p25),
    b50 = points.map((d) => d.p75 - d.p25);
  const stackA = name + "a",
    stackB = name + "b";
  return [
    {
      type: "line" as const,
      data: lo,
      stack: stackA,
      symbol: "none",
      lineStyle: { opacity: 0 },
      tooltip: { show: false },
      silent: true,
    },
    {
      type: "line" as const,
      data: b80,
      stack: stackA,
      symbol: "none",
      lineStyle: { opacity: 0 },
      areaStyle: { color: alpha(color, 0.14) },
      tooltip: { show: false },
      silent: true,
    },
    {
      type: "line" as const,
      data: lo50,
      stack: stackB,
      symbol: "none",
      lineStyle: { opacity: 0 },
      tooltip: { show: false },
      silent: true,
    },
    {
      type: "line" as const,
      data: b50,
      stack: stackB,
      symbol: "none",
      lineStyle: { opacity: 0 },
      areaStyle: { color: alpha(color, 0.26) },
      tooltip: { show: false },
      silent: true,
    },
    {
      type: "line" as const,
      name,
      data: points.map((d) => d.p50),
      symbol: "none",
      lineStyle: { color, width: 2.5 },
      markPoint: riskDates.length
        ? {
            symbol: "pin",
            symbolSize: 34,
            itemStyle: { color: p.risk },
            label: { formatter: "!", color: p.card, fontWeight: "bold" },
            data: riskDates
              .map((dt) => {
                const i = points.findIndex((x) => x.date === dt);
                return { name: "Риск", coord: [i, points[i]?.p10 ?? 0] };
              })
              .filter((x) => x.coord[0] >= 0),
          }
        : undefined,
    },
  ];
}

export function FanChart({
  points,
  riskDates = [],
  height = 300,
  payments = [],
  compareWith,
  alt,
  onDay,
  dip,
}: {
  points: BalancePoint[];
  riskDates?: string[];
  height?: number;
  payments?: { date: string; name: string }[];
  compareWith?: BalancePoint[];
  /** The day the most likely balance first goes below zero: marked with a line and a caption. */
  dip?: string | null;
  /** A second dashed median shown next to the forecast. */
  alt?: { name: string; points: BalancePoint[] };
  /** Opens the day that was clicked. */
  onDay?: (date: string) => void;
}) {
  const first = points[0],
    last = points[points.length - 1];
  return (
    <Chart
      height={height}
      onIndex={onDay && ((i) => points[i] && onDay(points[i].date))}
      label={`Прогноз баланса с ${first?.date} по ${last?.date}: медиана к концу ${formatMoneyShort(last?.p50 ?? 0)}, диапазон 80% от ${formatMoneyShort(last?.p10 ?? 0)} до ${formatMoneyShort(last?.p90 ?? 0)}.`}
      option={(p) => ({
        ...baseAxis(p),
        tooltip: {
          ...baseAxis(p).tooltip,
          formatter: (params: unknown) => {
            const arr = params as { dataIndex: number }[];
            const d = points[arr[0]?.dataIndex ?? 0];
            if (!d) return "";
            const c = compareWith?.[arr[0].dataIndex];
            return (
              `<b>${formatDayShort(d.date)}</b><br/>Скорее всего: <b>${formatMoneyShort(d.p50)}</b><br/>8 из 10 случаев: ${formatMoneyShort(d.p10)} … ${formatMoneyShort(d.p90)}` +
              (c ? `<br/><span style="opacity:.7">База: ${formatMoneyShort(c.p50)}</span>` : "") +
              (alt?.points[arr[0].dataIndex]
                ? `<br/><span style="opacity:.7">${alt.name}: ${formatMoneyShort(alt.points[arr[0].dataIndex].p50)}</span>`
                : "")
            );
          },
        },
        xAxis: {
          type: "category",
          data: points.map((d) => formatDayShort(d.date)),
          boundaryGap: false,
          axisLine: { lineStyle: { color: p.border } },
          axisTick: { show: false },
          axisLabel: { interval: Math.ceil(points.length / 7) },
        },
        yAxis: {
          type: "value",
          splitLine: { lineStyle: { color: p.border, type: "dashed" } },
          axisLabel: { formatter: (v: number) => formatMoneyShort(v).replace(" ₸", "") },
        },
        series: [
          ...(compareWith
            ? [
                {
                  type: "line" as const,
                  name: "База",
                  data: compareWith.map((d) => d.p50),
                  symbol: "none",
                  lineStyle: { color: p["muted-foreground"], width: 1.5, type: "dashed" as const },
                },
              ]
            : []),
          ...(alt
            ? [
                {
                  type: "line" as const,
                  name: alt.name,
                  data: alt.points.map((d) => d.p50),
                  symbol: "none",
                  lineStyle: { color: p["muted-foreground"], width: 1.5, type: "dashed" as const },
                },
              ]
            : []),
          ...fanSeries(points, compareWith ? p.risk : p.primary, "Прогноз", p, riskDates),
          {
            type: "line" as const,
            data: [],
            markLine: {
              silent: true,
              symbol: "none",
              lineStyle: { color: p.risk, type: "solid", width: 1 },
              label: { formatter: "0 ₸", color: p.risk },
              data: [{ yAxis: 0 }],
            },
          },
          ...(payments.length
            ? [
                {
                  type: "line" as const,
                  data: [],
                  markLine: {
                    silent: true,
                    symbol: "none",
                    lineStyle: {
                      color: alpha(p["muted-foreground"], 0.35),
                      type: "dotted" as const,
                    },
                    label: { show: false },
                    data: payments.map((pm) => ({ xAxis: formatDayShort(pm.date) })),
                  },
                },
              ]
            : []),
          ...(dip
            ? [
                {
                  type: "line" as const,
                  data: [],
                  markLine: {
                    silent: true,
                    symbol: "none",
                    lineStyle: { color: p.risk, type: "solid" as const, width: 1.5 },
                    label: {
                      formatter: `${formatDayShort(dip)}: уходит в минус`,
                      color: p.risk,
                      position: "insideEndTop" as const,
                    },
                    data: [{ xAxis: formatDayShort(dip) }],
                  },
                },
              ]
            : []),
        ],
      })}
    />
  );
}

export function Sparkline({
  data,
  height = 48,
  color,
}: {
  data: number[];
  height?: number;
  color?: string;
}) {
  return (
    <Chart
      height={height}
      label={`Динамика: от ${data[0]} до ${data[data.length - 1]}`}
      option={(p) => ({
        grid: { left: 0, right: 0, top: 4, bottom: 4 },
        xAxis: { type: "category", show: false, data: data.map((_, i) => i) },
        yAxis: { type: "value", show: false, scale: true },
        series: [
          {
            type: "line",
            data,
            symbol: "none",
            smooth: true,
            lineStyle: { color: color ? p[color] : p.primary, width: 2 },
            areaStyle: { color: alpha(color ? p[color] : p.primary, 0.12) },
          },
        ],
      })}
    />
  );
}

/** «Сравнить два варианта»: the most likely balance of each on one time line. `high` is the second variant at the
 * other end of an exchange rate range. */
export function CompareChart({
  names,
  a,
  b,
  high,
  height = 260,
  onDay,
}: {
  names: [string, string];
  a: BalancePoint[];
  b: BalancePoint[];
  high?: BalancePoint[];
  height?: number;
  onDay?: (date: string) => void;
}) {
  const end = a[a.length - 1];
  return (
    <Chart
      height={height}
      onIndex={onDay && ((i) => a[i] && onDay(a[i].date))}
      label={`Остаток до ${end?.date}: «${names[0]}» ${formatMoneyShort(end?.p50 ?? 0)}, «${names[1]}» ${formatMoneyShort(b[b.length - 1]?.p50 ?? 0)}.`}
      option={(p) => {
        const line = (
          name: string,
          points: BalancePoint[],
          color: string,
          dashed: boolean,
          width: number,
        ) => ({
          type: "line" as const,
          name,
          symbol: "none",
          data: points.map((d) => d.p50),
          lineStyle: { color, width, type: dashed ? ("dashed" as const) : ("solid" as const) },
          itemStyle: { color },
        });
        return {
          ...baseAxis(p),
          tooltip: {
            ...baseAxis(p).tooltip,
            valueFormatter: (v: unknown) => formatMoneyShort(Number(v)),
          },
          xAxis: {
            type: "category",
            data: a.map((d) => formatDayShort(d.date)),
            boundaryGap: false,
            axisLine: { lineStyle: { color: p.border } },
            axisTick: { show: false },
            axisLabel: { interval: Math.ceil(a.length / 6) },
          },
          yAxis: {
            type: "value",
            splitLine: { lineStyle: { color: p.border, type: "dashed" } },
            axisLabel: { formatter: (v: number) => formatMoneyShort(v).replace(" ₸", "") },
          },
          series: [
            line(names[0], a, p["muted-foreground"], true, 2),
            line(names[1], b, p.primary, false, 2.5),
            ...(high ? [line(`${names[1]}, курс выше`, high, p.primary, true, 1.5)] : []),
            {
              type: "line" as const,
              data: [],
              markLine: {
                silent: true,
                symbol: "none",
                lineStyle: { color: p.risk, type: "solid" as const, width: 1 },
                label: { formatter: "0 ₸", color: p.risk },
                data: [{ yAxis: 0 }],
              },
            },
          ],
        };
      }}
    />
  );
}
