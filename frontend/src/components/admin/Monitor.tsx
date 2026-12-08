import { useQuery } from "@tanstack/react-query";
import { adminApi } from "@/api/admin";
import { Panel } from "@/components/navigator/shared";
import { FormError } from "@/components/navigator/live/forms";
import { rolesRu } from "@/i18n/ru-admin";

const t = rolesRu.admin;
const when = (iso: string) => new Date(iso).toLocaleString("ru-RU");

/** Alerts, health of the system and statement imports. */
export function Monitor() {
  const alerts = useQuery({ queryKey: ["admin", "alerts"], queryFn: adminApi.alerts });
  const health = useQuery({ queryKey: ["admin", "health"], queryFn: adminApi.health });
  const imports = useQuery({ queryKey: ["admin", "imports"], queryFn: adminApi.imports });
  return (
    <>
      <Panel title={t.alerts}>
        {alerts.data?.length === 0 && <p className="nav-small">{t.noAlerts}</p>}
        <ul className="adm-list">
          {(alerts.data ?? []).map((a, n) => (
            <li key={n}>
              {t.alertKinds[a.kind] ?? a.kind}: {a.email ?? `#${a.userId}`} · {a.count} ·{" "}
              {when(a.lastAt)}
            </li>
          ))}
        </ul>
        <FormError error={alerts.error} />
      </Panel>
      <Panel title={t.health}>
        <div className="adm-scroll">
          <table className="adm-table">
            <tbody>
              {(health.data ?? []).map((h) => (
                <tr key={h.key}>
                  <td>{t.healthKeys[h.key] ?? h.key}</td>
                  <td className="adm-mono">{h.value ?? t.healthUnknown}</td>
                  <td>{h.at ? when(h.at) : ""}</td>
                  <td>{h.ok === null ? "" : h.ok ? t.healthOk : <strong>{t.healthBad}</strong>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <FormError error={health.error} />
      </Panel>
      <Panel title={t.banks}>
        <div className="adm-scroll">
          <table className="adm-table">
            <thead>
              <tr>
                <th>{t.bank}</th>
                <th>{t.done}</th>
                <th>{t.review}</th>
                <th>{t.colWhen}</th>
              </tr>
            </thead>
            <tbody>
              {(imports.data?.banks ?? []).map((b) => (
                <tr key={b.bank}>
                  <td>{b.bank}</td>
                  <td>{b.done}</td>
                  <td>{b.needsReview}</td>
                  <td>{when(b.lastAt)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3>{t.failures}</h3>
        {imports.data?.failures.length === 0 && <p className="nav-small">{t.noFailures}</p>}
        <ul className="adm-list">
          {(imports.data?.failures ?? []).map((f, n) => (
            <li key={n}>
              {when(f.at)} · {f.email ?? `#${f.userId}`} · {f.detail}
            </li>
          ))}
        </ul>
        <FormError error={imports.error} />
      </Panel>
    </>
  );
}
