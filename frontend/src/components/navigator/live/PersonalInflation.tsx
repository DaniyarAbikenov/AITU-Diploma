import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { Chart, baseAxis } from "@/components/charts";
import { EstimateNote } from "@/components/kit";
import { ru } from "@/i18n/ru";
import { formatPercent } from "@/lib/format";
import { Panel } from "../shared";
import { Missing } from "./common";

const t = ru.macro;

/** Personal inflation by the structure of the user's spending and what each category adds to it (services/macro).
 * It lived in «Цены и курс»; it is about the user's own operations, so it sits under them now (SoT-018). */
export function PersonalInflation() {
  const pi = useQuery(q.personalInflation);
  const p = pi.data;
  return (
    <>
      <Panel title={t.inflationTitle}>
        {pi.isPending ? (
          <p className="nav-small">{ru.common.loading}</p>
        ) : !p || pi.isError ? (
          <Missing>{t.noData}</Missing>
        ) : (
          <>
            <p className="nav-large">
              {t.inflationLine(formatPercent(p.personal, 1), formatPercent(p.official, 1))}
            </p>
            <EstimateNote asOf={p.as_of} model={p.model_version} />
          </>
        )}
        <p className="nav-small">{t.source}</p>
      </Panel>
      <Panel title={t.contributionsTitle}>
        {p && p.contributions.length ? (
          <Chart
            height={280}
            label={`${t.contributionsTitle}: ${p.contributions.map((c) => `${c.category} ${c.pp} п.п.`).join(", ")}`}
            option={(pal) => {
              let acc = 0;
              const helper: number[] = [],
                vals: number[] = [];
              p.contributions.forEach((c) => {
                helper.push(acc);
                vals.push(c.pp);
                acc += c.pp;
              });
              return {
                ...baseAxis(pal),
                tooltip: { show: false },
                grid: { left: 4, right: 8, top: 20, bottom: 4, containLabel: true },
                xAxis: {
                  type: "category",
                  data: [...p.contributions.map((c) => c.category), t.total],
                  axisLabel: { interval: 0, rotate: 30 },
                },
                yAxis: { type: "value", axisLabel: { formatter: "{value} п.п." } },
                series: [
                  {
                    type: "bar",
                    stack: "w",
                    data: [...helper, 0],
                    itemStyle: { color: "transparent" },
                    silent: true,
                  },
                  {
                    type: "bar",
                    stack: "w",
                    data: [
                      ...vals.map((v) => ({ value: v, itemStyle: { color: pal.accent } })),
                      { value: +acc.toFixed(1), itemStyle: { color: pal.primary } },
                    ],
                    label: {
                      show: true,
                      position: "top",
                      formatter: (x: { value: number }) => String(x.value).replace(".", ","),
                    },
                  },
                ],
              };
            }}
          />
        ) : (
          <Missing>{t.noData}</Missing>
        )}
      </Panel>
    </>
  );
}
