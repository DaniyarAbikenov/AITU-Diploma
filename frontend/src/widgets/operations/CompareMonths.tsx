import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import { Chart, baseAxis } from "@/shared/ui/charts";
import { ru } from "@/shared/i18n/ru";
import { compareMonths } from "@/shared/lib/month-compare";
import { compact, money } from "@/shared/model/model";
import { Missing } from "@/shared/ui/common";
import { Loading } from "@/shared/ui/kit";

const t = ru.tools;

/**
 * Spending by category in a month against the previous one. With "all months" or an unknown month
 * the caller passes the latest month with data, or "" when there is none: no request is sent then.
 */
export function CompareMonths({ month }: { month: string }) {
  const valid = /^\d{4}-(0[1-9]|1[0-2])$/.test(month);
  const s = useQuery({ ...q.summary(month), enabled: valid });
  const cats = useQuery(q.categories);
  const name = (id: string) => cats.data?.find((c) => c.id === id)?.name ?? id;
  const rows = (s.data?.topCategories ?? []).filter((r) => r.amount > 0 || r.prev > 0);
  const cmp = compareMonths(rows);
  const signed = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "") + money(Math.abs(v));
  const change = (delta: number, pct: number | null) =>
    delta === 0
      ? t.compareSame
      : pct == null
        ? `${signed(delta)}, ${t.compareNew}`
        : `${signed(delta)}, ${pct > 0 ? "+" : ""}${pct} %`;
  if (!valid) return <Missing>{t.compareNoData}</Missing>;
  return (
    <>
      {s.isPending ? (
        <Loading rows={2} h={44} />
      ) : s.isError ? (
        <p className="nav-error" role="alert">
          {s.error.message}
        </p>
      ) : !rows.length ? (
        <Missing>{t.compareEmpty}</Missing>
      ) : (
        <Chart
          paletteScope=".navigator"
          height={Math.max(240, rows.length * 34)}
          label={rows
            .map((r) => `${name(r.categoryId)} ${compact(r.amount)} против ${compact(r.prev)}`)
            .join("; ")}
          option={(p) => ({
            ...baseAxis(p),
            legend: {
              data: [t.prevMonth, t.thisMonth],
              top: 0,
              textStyle: { color: p["muted-foreground"] },
            },
            grid: { left: 14, right: 28, top: 30, bottom: 4, containLabel: true },
            xAxis: {
              type: "value",
              // on a phone five labels run into each other
              splitNumber: 3,
              axisLabel: { formatter: (v: number) => compact(v), hideOverlap: true },
            },
            yAxis: { type: "category", inverse: true, data: rows.map((r) => name(r.categoryId)) },
            series: [
              {
                name: t.prevMonth,
                type: "bar",
                data: rows.map((r) => r.prev),
                itemStyle: { color: p.border },
              },
              {
                name: t.thisMonth,
                type: "bar",
                data: rows.map((r) => r.amount),
                itemStyle: { color: p.primary },
              },
            ],
          })}
        />
      )}
      {!s.isPending && !s.isError && rows.length > 0 && (
        <>
          <p className="nav-small">{t.compareTotal(change(cmp.delta, cmp.pct))}</p>
          {cmp.changes.length > 0 && (
            <div className="nav-live-list" aria-label={t.compareChanges}>
              <p className="nav-small">{t.compareChanges}</p>
              {cmp.changes.slice(0, 3).map((r) => (
                <div className="nav-live-row" key={r.categoryId}>
                  <span>{name(r.categoryId)}</span>
                  <strong>{change(r.delta, r.pct)}</strong>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}
