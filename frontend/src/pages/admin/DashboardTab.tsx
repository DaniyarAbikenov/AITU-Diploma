import { useQuery } from "@tanstack/react-query";
import { formatDateTime as when } from "@/shared/lib/format";
import { crmApi, type Point } from "@/shared/api/support";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { rolesRu } from "@/shared/i18n/ru-admin";

const t = rolesRu.crm;
const num = (n: number) => n.toLocaleString("ru-RU");

function Tile({ label, value, warn }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className="adm-tile" data-warn={warn && value > 0 ? "" : undefined}>
      <span className="adm-tile-value">{num(value)}</span>
      <span className="adm-tile-label">{label}</span>
    </div>
  );
}

function Bars({ title, points }: { title: string; points: Point[] }) {
  const max = Math.max(1, ...points.map((p) => p.value));
  const width = 100 / points.length;
  return (
    <figure className="adm-chart">
      <figcaption>{title}</figcaption>
      <svg
        viewBox="0 0 100 40"
        preserveAspectRatio="none"
        role="img"
        aria-label={`${title}: ${points.map((p) => `${p.day} ${p.value}`).join(", ")}`}
      >
        {points.map((p, i) => (
          <rect
            key={p.day}
            x={i * width + width * 0.12}
            width={width * 0.76}
            y={40 - (p.value / max) * 38}
            height={(p.value / max) * 38 + 0.01}
            rx="0.6"
          >
            <title>{`${p.day}: ${p.value}`}</title>
          </rect>
        ))}
      </svg>
      <div className="adm-chart-axis">
        <span>{points[0]?.day.slice(5)}</span>
        <span>{`макс. ${num(max)}`}</span>
        <span>{points.at(-1)?.day.slice(5)}</span>
      </div>
    </figure>
  );
}

/** The CRM overview: people, who is online, sign-ins, loaded operations, support and failures, and what is unusual. */
export function DashboardTab() {
  const dash = useQuery({
    queryKey: ["admin", "dashboard"],
    queryFn: crmApi.dashboard,
    refetchInterval: 60_000,
  });
  const odd = useQuery({
    queryKey: ["admin", "anomalies"],
    queryFn: crmApi.anomalies,
    refetchInterval: 60_000,
  });
  const d = dash.data;
  return (
    <>
      <Panel title={t.anomalies}>
        {odd.data?.length === 0 && <p className="nav-small">{t.noAnomalies}</p>}
        <ul className="adm-list">
          {(odd.data ?? []).map((a, n) => (
            <li key={n} data-severity={a.severity}>
              {t.severity[a.severity]}: {t.anomalyKinds[a.kind] ?? a.kind}
              {a.email ? ` · ${a.email}` : a.userId ? ` · #${a.userId}` : ""} · {a.count}
              {a.lastAt ? ` · ${when(a.lastAt)}` : ""}
            </li>
          ))}
        </ul>
        <FormError error={odd.error} />
      </Panel>
      {d && (
        <>
          <Panel title={t.groups.people}>
            <div className="adm-tiles">
              <Tile label={t.stats.total} value={d.users.total} />
              <Tile label={t.stats.active} value={d.users.active} />
              <Tile label={t.stats.withData} value={d.users.withData} />
              <Tile label={t.stats.blocked} value={d.users.blocked} warn />
              <Tile label={t.stats.deleted} value={d.users.deleted} />
              <Tile label={t.stats.newToday} value={d.newUsers.today} />
              <Tile label={t.stats.newWeek} value={d.newUsers.week} />
              <Tile label={t.stats.newMonth} value={d.newUsers.month} />
            </div>
            <Bars title={t.charts.signups} points={d.signups} />
            <h3>{t.charts.sources}</h3>
            <ul className="adm-list">
              {(d.sources ?? []).map((s) => (
                <li key={s.source ?? ""}>
                  {s.source ?? t.charts.noSource}: {t.charts.sourceRow(s.people, s.withData)}
                </li>
              ))}
            </ul>
          </Panel>
          <Panel title={t.groups.online}>
            <p className="nav-small">{t.onlineHint}</p>
            <div className="adm-tiles">
              <Tile label={t.stats.online} value={d.online} />
              <Tile label={t.stats.activeNow} value={d.activeNow} />
              <Tile label={t.stats.dau} value={d.dau} />
              <Tile label={t.stats.wau} value={d.wau} />
              <Tile label={t.stats.mau} value={d.mau} />
              <Tile label={t.stats.logins} value={d.logins24h} />
              <Tile label={t.stats.logouts} value={d.logouts24h} />
              <Tile label={t.stats.failed} value={d.failedLogins24h} warn />
            </div>
            <div className="adm-charts">
              <Bars title={t.charts.logins} points={d.logins} />
              <Bars title={t.charts.hourly} points={d.hourly} />
            </div>
          </Panel>
          <Panel title={t.groups.data}>
            <div className="adm-tiles">
              <Tile label={t.stats.opsTotal} value={d.operations.total} />
              <Tile label={t.stats.loaded24h} value={d.operations.loaded24h} />
              <Tile label={t.stats.loaded7d} value={d.operations.loaded7d} />
              <Tile label={t.stats.importsDone} value={d.imports.done7d} />
              <Tile label={t.stats.importsFailed} value={d.imports.failed7d} warn />
              <Tile label={t.stats.review} value={d.imports.needReview7d} />
            </div>
            <Bars title={t.charts.loaded} points={d.loaded} />
          </Panel>
          <Panel title={t.groups.support}>
            <div className="adm-tiles">
              <Tile label={t.stats.supportWaiting} value={d.support.waiting} warn />
              <Tile label={t.stats.supportChatting} value={d.support.chatting} />
              <Tile label={t.stats.problems} value={d.problems.open} warn />
              <Tile label={t.stats.files} value={d.problems.withFile} />
              <Tile label={t.stats.errors} value={d.errors24h} warn />
            </div>
            <p className="nav-small">{when(d.at)}</p>
          </Panel>
        </>
      )}
      <FormError error={dash.error} />
    </>
  );
}
