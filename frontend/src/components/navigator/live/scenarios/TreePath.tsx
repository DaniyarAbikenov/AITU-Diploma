import type { DecisionTree } from "@/api/types";
import { alpha, baseAxis, Chart } from "@/components/charts";
import { ru } from "@/i18n/ru";
import { formatMoney, formatMoneyShort } from "@/lib/format";

const t = ru.tree;

/** «янв 27»: month 1 is the month of `asOf`. */
export function monthName(asOf: string, month: number) {
  const [y, m] = asOf.split("-").map(Number);
  return new Date(y!, m! - 1 + month - 1, 1)
    .toLocaleDateString("ru-RU", { month: "short", year: "2-digit" })
    .replace(/\.| г\.?/g, "");
}

export function TreePath({
  data,
  onStart,
}: {
  data: DecisionTree;
  onStart: (id: string, month: number) => void;
}) {
  const sel = data.selected;
  if (!sel) return null;
  const n = data.horizonMonths;
  const months = Array.from({ length: n }, (_, i) => i + 1);
  const moves = new Map(data.moves.map((m) => [m.id, m]));
  const bar = (from: number, to: number) => ({
    left: `${((from - 1) / n) * 100}%`,
    width: `${(Math.max(to - from + 1, 0) / n) * 100}%`,
  });
  const labels = [t.now, ...months.map((m) => monthName(data.asOf, m))];
  return (
    <>
      <div className="tr-scroll">
        <div className="tr-gantt">
          <div className="tr-row" aria-hidden="true">
            <span />
            <span className="tr-months">
              {months.map((m) => (
                <span key={m}>{monthName(data.asOf, m).split(" ")[0]}</span>
              ))}
            </span>
            <span />
          </div>
          <div className="tr-row">
            <span>
              <strong>{data.shock.title}</strong>
            </span>
            <span className="tr-track">
              <span className="tr-bar tr-bar-shock" style={bar(sel.shock.from, sel.shock.to)} />
            </span>
            <span />
          </div>
          {sel.steps.map((s) => {
            const m = moves.get(s.id)!;
            return (
              <div className="tr-row" key={s.id}>
                <span>
                  <strong>
                    {m.title}
                    {m.specialist ? " ★" : ""}
                  </strong>
                  <span className="nav-small">
                    {m.note}
                    {m.temporary ? ` · ${t.temporary}` : ""}
                  </span>
                </span>
                <span className="tr-track">
                  <span className="tr-bar" style={bar(s.start, m.once ? s.start : s.end)} />
                </span>
                <label className="tr-start">
                  <span className="nav-small">{t.start(monthName(data.asOf, s.start))}</span>
                  <input
                    type="range"
                    min={s.earliest}
                    max={Math.max(n, s.earliest)}
                    value={s.start}
                    aria-label={t.startOf(m.title)}
                    onChange={(e) => onStart(s.id, Number(e.target.value))}
                  />
                </label>
              </div>
            );
          })}
        </div>
      </div>
      <h3>{t.chart}</h3>
      <Chart
        label={t.chart}
        paletteScope=".navigator"
        height={240}
        option={(p) => ({
          ...baseAxis(p),
          tooltip: { ...baseAxis(p).tooltip, valueFormatter: (v: number) => formatMoney(v) },
          legend: { bottom: 0, data: [t.without, t.with] },
          grid: { left: 8, right: 12, top: 16, bottom: 32, containLabel: true },
          xAxis: { type: "category", data: labels, boundaryGap: false },
          yAxis: {
            type: "value",
            axisLabel: { formatter: (v: number) => formatMoneyShort(v) },
            splitLine: { lineStyle: { color: p.border } },
          },
          series: [
            {
              name: t.without,
              type: "line",
              data: sel.money.without,
              symbol: "none",
              lineStyle: { type: "dashed", color: p["muted-foreground"] },
              itemStyle: { color: p["muted-foreground"] },
            },
            {
              name: t.with,
              type: "line",
              data: sel.money.with,
              symbol: "none",
              lineStyle: { width: 3, color: p.primary },
              itemStyle: { color: p.primary },
              markLine: {
                silent: true,
                symbol: "none",
                label: { show: false },
                lineStyle: { color: alpha(p.risk!, 0.8) },
                data: [{ yAxis: 0 }],
              },
            },
          ],
        })}
      />
      <p>
        {sel.gapWith
          ? t.gapWith(monthName(data.asOf, sel.gapWith))
          : t.noGap(formatMoney(sel.money.with.at(-1) ?? 0))}{" "}
        {sel.gapWithout ? t.gapWithout(monthName(data.asOf, sel.gapWithout)) : ""}
      </p>
    </>
  );
}
