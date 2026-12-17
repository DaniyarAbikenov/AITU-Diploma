import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { adminApi, type ErrorFilter } from "@/api/admin";
import { Panel } from "@/components/navigator/shared";
import { FormError } from "@/components/navigator/live/forms";
import { rolesRu } from "@/i18n/ru-admin";
import { DateInput } from "@/components/ui/date-input";
import { Select } from "@/components/ui/select";

const t = rolesRu.admin;
const e = t.errs;
const when = (iso: string) => new Date(iso).toLocaleString("ru-RU");

/** The error log: what breaks most often, the list with filters, and the traceback of one error. */
export function ErrorsTab() {
  const [filter, setFilter] = useState<ErrorFilter>({});
  const [open, setOpen] = useState<number | null>(null);
  const groups = useQuery({
    queryKey: ["admin", "error-groups"],
    queryFn: () => adminApi.errorGroups(),
  });
  const users = useQuery({ queryKey: ["admin", "users", ""], queryFn: () => adminApi.users() });
  const rows = useQuery({
    queryKey: ["admin", "errors", filter],
    queryFn: () => adminApi.errors(filter),
  });
  const detail = useQuery({
    queryKey: ["admin", "error", open],
    queryFn: () => adminApi.errorDetail(open as number),
    enabled: open !== null,
  });
  const set = (k: keyof ErrorFilter, v: string) => setFilter((f) => ({ ...f, [k]: v }));
  const who = (id: number | null, email: string | null) => email ?? (id ? `#${id}` : "—");
  return (
    <>
      <Panel title={e.groups}>
        {groups.data?.length === 0 && <p className="nav-small">{e.noGroups}</p>}
        <div className="adm-scroll">
          <table className="adm-table">
            {groups.data && groups.data.length > 0 && (
              <thead>
                <tr>
                  <th>{e.type}</th>
                  <th>{e.route}</th>
                  <th>{e.count}</th>
                  <th>{e.people}</th>
                  <th>{e.last}</th>
                  <th />
                </tr>
              </thead>
            )}
            <tbody>
              {(groups.data ?? []).map((g) => (
                <tr key={g.fingerprint}>
                  <td className="adm-mono">{g.type}</td>
                  <td className="adm-mono">{g.route}</td>
                  <td>{g.count}</td>
                  <td>{g.users}</td>
                  <td>{when(g.lastAt)}</td>
                  <td>
                    <button className="nav-secondary" onClick={() => setOpen(g.lastId)}>
                      {e.open}
                    </button>{" "}
                    <button
                      className="nav-secondary"
                      onClick={() => setFilter({ fingerprint: g.fingerprint })}
                    >
                      {e.showSame}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <FormError error={groups.error} />
      </Panel>
      <Panel title={e.list}>
        <p className="nav-small">{e.hidden}</p>
        <div className="adm-row">
          <label className="nav-field">
            {e.level}
            <Select value={filter.level ?? ""} onChange={(v) => set("level", v.target.value)}>
              <option value="">{e.allLevels}</option>
              {Object.entries(e.levels).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </label>
          <label className="nav-field">
            {e.source}
            <Select value={filter.source ?? ""} onChange={(v) => set("source", v.target.value)}>
              <option value="">{e.allSources}</option>
              {Object.entries(e.sources).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </Select>
          </label>
          <label className="nav-field">
            {e.user}
            <Select value={filter.user ?? ""} onChange={(v) => set("user", v.target.value)}>
              <option value="">{e.allUsers}</option>
              {(users.data ?? []).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.email}
                </option>
              ))}
            </Select>
          </label>
          <label className="nav-field">
            {e.status}
            <input
              inputMode="numeric"
              value={filter.status ?? ""}
              onChange={(v) => set("status", v.target.value.replace(/\D/g, "").slice(0, 3))}
            />
          </label>
          <label className="nav-field">
            {e.route}
            <input value={filter.route ?? ""} onChange={(v) => set("route", v.target.value)} />
          </label>
          <label className="nav-field">
            {e.requestId}
            <input
              value={filter.request_id ?? ""}
              onChange={(v) => set("request_id", v.target.value.trim())}
            />
          </label>
          <label className="nav-field">
            {e.search}
            <input value={filter.q ?? ""} onChange={(v) => set("q", v.target.value)} />
          </label>
          <label className="nav-field">
            {t.from}
            <DateInput presets="past" onValueChange={(v) => set("date_from", v)} />
          </label>
          <label className="nav-field">
            {t.to}
            <DateInput presets="past" onValueChange={(v) => set("date_to", v)} />
          </label>
          <button className="nav-secondary" onClick={() => setFilter({})}>
            {e.reset}
          </button>
        </div>
        {rows.data?.length === 0 && <p className="nav-small">{e.empty}</p>}
        <div className="adm-scroll">
          <table className="adm-table">
            <thead>
              <tr>
                <th>{t.colWhen}</th>
                <th>{e.status}</th>
                <th>{e.type}</th>
                <th>{e.route}</th>
                <th>{t.colWho}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {(rows.data ?? []).map((r) => (
                <tr key={r.id} aria-selected={open === r.id}>
                  <td>{when(r.at)}</td>
                  <td>
                    {r.status ?? "—"} <span className="nav-small">{e.sources[r.source]}</span>
                  </td>
                  <td className="adm-mono">{r.type}</td>
                  <td className="adm-mono">
                    {r.method} {r.route}
                  </td>
                  <td>{who(r.actorId, r.actorEmail)}</td>
                  <td>
                    <button className="nav-secondary" onClick={() => setOpen(r.id)}>
                      {e.open}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <FormError error={rows.error} />
      </Panel>
      {open !== null && detail.data && (
        <Panel title={`${detail.data.type} · #${detail.data.id}`}>
          <p className="nav-small">
            {when(detail.data.at)} · {e.levels[detail.data.level]} · {detail.data.status ?? "—"} ·{" "}
            {e.sources[detail.data.source]} · {e.same(detail.data.sameCount)}
          </p>
          <p className="adm-mono">
            {detail.data.method} {detail.data.path ?? detail.data.route}
          </p>
          {detail.data.requestId && (
            <p className="nav-small">
              {e.requestId}: <span className="adm-mono">{detail.data.requestId}</span>
            </p>
          )}
          <p className="nav-small">
            {t.colUser}: {who(detail.data.actorId, detail.data.actorEmail)}
            {detail.data.impersonatorId ? ` (${t.asUser(`#${detail.data.impersonatorId}`)})` : ""}
          </p>
          {detail.data.message && <p className="adm-mono">{detail.data.message}</p>}
          {detail.data.query && (
            <p className="nav-small">
              {e.query}: <span className="adm-mono">{detail.data.query}</span>
            </p>
          )}
          {detail.data.stack && (
            <>
              <h3>{e.stack}</h3>
              <pre className="adm-mono nav-stack">{detail.data.stack}</pre>
            </>
          )}
          {detail.data.context && (
            <>
              <h3>{e.context}</h3>
              <pre className="adm-mono nav-stack">
                {Object.entries(detail.data.context)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join("\n")}
              </pre>
            </>
          )}
          <button className="nav-secondary" onClick={() => setOpen(null)}>
            {t.close}
          </button>
        </Panel>
      )}
      <FormError error={detail.error} />
    </>
  );
}
