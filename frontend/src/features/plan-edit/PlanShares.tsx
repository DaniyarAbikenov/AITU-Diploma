import { Chart, alpha } from "@/shared/ui/charts";
import type { IncomeSource, Obligation } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { incomeShares, obligationShares, type Share } from "@/shared/lib/plan-shares";
import { formatMonth } from "@/shared/lib/navigator-live";
import { todayIn } from "@/shared/lib/safe-to-spend";
import { money } from "@/shared/model/model";

const SHADES = [1, 0.75, 0.55, 0.4, 0.28, 0.2, 0.14];
const shade = (p: Record<string, string>, i: number) =>
  alpha(p.primary, SHADES[Math.min(i, SHADES.length - 1)]);

function List({ rows, sign }: { rows: Share[]; sign: string }) {
  return (
    <ul className="nv-shares-list">
      {rows.map((r, i) => (
        <li key={r.key}>
          <i
            style={{
              background: `color-mix(in oklch, var(--primary) ${Math.round(SHADES[Math.min(i, SHADES.length - 1)] * 100)}%, transparent)`,
            }}
          />
          <span>{r.label}</span>
          <strong>
            {sign}
            {money(Math.round(r.amount))}
          </strong>
          <span className="nv-share-part">{Math.round(r.part * 100)}%</span>
        </li>
      ))}
    </ul>
  );
}

/** Mandatory payments of the month by kind. A donut: a few parts of one whole, and the middle says the total. */
export function ObligationShares({
  obligations,
  month = todayIn().slice(0, 7),
}: {
  obligations: Obligation[];
  month?: string;
}) {
  const rows = obligationShares(obligations, month, ru.obligationKind);
  const now = month === todayIn().slice(0, 7);
  const unit = now ? "в месяц" : `за ${formatMonth(month)}`;
  if (rows.length < 2) return null;
  const total = rows.reduce((s, r) => s + r.amount, 0);
  return (
    <div className="nv-shares">
      <Chart
        height={200}
        label={`Обязательные платежи ${unit}: ${rows.map((r) => `${r.label} ${Math.round(r.part * 100)}%`).join(", ")}`}
        option={(p) => ({
          animation: false,
          series: [
            {
              type: "pie",
              radius: ["58%", "86%"],
              center: ["50%", "50%"],
              label: { show: false },
              itemStyle: { borderColor: p.card, borderWidth: 2 },
              data: rows.map((r, i) => ({
                name: r.label,
                value: r.amount,
                itemStyle: { color: shade(p, i) },
              })),
            },
          ],
          graphic: {
            type: "text",
            left: "center",
            top: "middle",
            style: {
              text: `${money(Math.round(total))}\n${unit}`,
              textAlign: "center",
              fill: p.foreground,
              fontSize: 15,
              lineHeight: 20,
            },
          },
        })}
      />
      <List rows={rows} sign="−" />
    </div>
  );
}

/** Income of the month by source. Bars: the sources are compared by size, and names can be long. */
export function IncomeShares({
  incomes,
  month = todayIn().slice(0, 7),
}: {
  incomes: IncomeSource[];
  month?: string;
}) {
  const rows = incomeShares(incomes, month);
  if (rows.length < 2) return null;
  const height = 24 + rows.length * 34;
  return (
    <div className="nv-shares">
      <Chart
        height={height}
        label={`Доход в месяц по источникам: ${rows.map((r) => `${r.label} ${Math.round(r.part * 100)}%`).join(", ")}`}
        option={(p) => ({
          animation: false,
          grid: { left: 0, right: 0, top: 4, bottom: 4 },
          xAxis: { type: "value", show: false, max: rows[0].amount },
          yAxis: { type: "category", show: false, inverse: true, data: rows.map((r) => r.label) },
          series: [
            {
              type: "bar",
              barWidth: 18,
              showBackground: true,
              backgroundStyle: { color: alpha(p.primary, 0.08), borderRadius: 6 },
              itemStyle: { borderRadius: 6 },
              data: rows.map((r, i) => ({ value: r.amount, itemStyle: { color: shade(p, i) } })),
            },
          ],
        })}
      />
      <List rows={rows} sign="+" />
    </div>
  );
}
