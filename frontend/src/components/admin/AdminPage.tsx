import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, type Role, type ScenarioReport } from "@/api/admin";
import { Panel } from "@/components/navigator/shared";
import { FormError } from "@/components/navigator/live/forms";
import { rolesRu } from "@/i18n/ru-admin";
import { useSession } from "@/lib/auth";
import "./admin.css";

const t = rolesRu.admin;
const TABS = ["users", "vars", "scenarios", "audit"] as const;
type Tab = (typeof TABS)[number];
const ROLES: Role[] = ["user", "observer", "operator", "admin"];
const when = (iso: string) => new Date(iso).toLocaleString("ru-RU");

export function AdminPage() {
  const session = useSession();
  const role = session?.user.role;
  const [tab, setTab] = useState<Tab>("users");
  if (session === undefined) return null;
  if (role !== "admin" && role !== "operator")
    return (
      <div className="adm-wrap">
        <Panel title={t.title}>
          <p>{t.denied}</p>
        </Panel>
      </div>
    );
  const tabs = role === "admin" ? TABS : (["users"] as const);
  return (
    <div className="adm-wrap">
      <h1>{t.title}</h1>
      <div className="adm-tabs" role="tablist">
        {tabs.map((k) => (
          <button
            key={k}
            role="tab"
            aria-selected={tab === k}
            className="nav-secondary"
            onClick={() => setTab(k)}
          >
            {t.tabs[k]}
          </button>
        ))}
      </div>
      {tab === "users" && <Users admin={role === "admin"} />}
      {tab === "vars" && role === "admin" && <Variables />}
      {tab === "scenarios" && role === "admin" && <Scenarios />}
      {tab === "audit" && role === "admin" && <Audit />}
    </div>
  );
}

function Users({ admin }: { admin: boolean }) {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const users = useQuery({
    queryKey: ["admin", "users", search],
    queryFn: () => adminApi.users(search),
  });
  const patch = useMutation({
    mutationFn: (v: { id: number; role?: Role; isActive?: boolean }) => adminApi.patchUser(v.id, v),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Panel title={t.tabs.users}>
      {!admin && <p className="nav-small">{t.readOnly}</p>}
      <label className="nav-field">
        {t.search}
        <input value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} />
      </label>
      {admin && <p className="nav-small">{t.roleNote}</p>}
      <div className="adm-scroll">
        <table className="adm-table">
          <thead>
            <tr>
              <th>{t.colEmail}</th>
              <th>{t.colName}</th>
              <th>{t.colRole}</th>
              <th>{t.colState}</th>
            </tr>
          </thead>
          <tbody>
            {(users.data ?? []).map((u) => (
              <tr key={u.id}>
                <td>{u.email}</td>
                <td>{u.name}</td>
                <td>
                  {admin ? (
                    <select
                      value={u.role}
                      aria-label={t.colRole}
                      onChange={(e) => patch.mutate({ id: u.id, role: e.target.value as Role })}
                    >
                      {ROLES.map((r) => (
                        <option key={r} value={r}>
                          {rolesRu.roles[r]}
                        </option>
                      ))}
                    </select>
                  ) : (
                    rolesRu.roles[u.role]
                  )}
                </td>
                <td>
                  {u.isActive ? t.active : t.blocked}{" "}
                  {admin && (
                    <button
                      className="nav-text-button"
                      onClick={() => patch.mutate({ id: u.id, isActive: !u.isActive })}
                    >
                      {u.isActive ? t.block : t.unblock}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <FormError error={users.error || patch.error} />
    </Panel>
  );
}

function Variables() {
  const qc = useQueryClient();
  const vars = useQuery({ queryKey: ["admin", "vars"], queryFn: adminApi.variables });
  const [open, setOpen] = useState<string | null>(null);
  const [bad, setBad] = useState<string | null>(null);
  const history = useQuery({
    queryKey: ["admin", "vars", open],
    queryFn: () => adminApi.variableVersions(open!),
    enabled: !!open,
  });
  const save = useMutation({
    mutationFn: (b: {
      key: string;
      value: unknown;
      category: string;
      titleRu: string;
      unit: string;
      note: string;
    }) =>
      adminApi.setVariable(b.key, {
        value: b.value,
        category: b.category,
        titleRu: b.titleRu || undefined,
        unit: b.unit || undefined,
        note: b.note || undefined,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "vars"] }),
  });
  return (
    <Panel title={t.tabs.vars}>
      <p className="nav-small">{t.varsText}</p>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          let value: unknown;
          try {
            value = JSON.parse(String(f.get("value")));
          } catch {
            setBad(t.badJson);
            return;
          }
          setBad(null);
          save.mutate({
            key: String(f.get("key")).trim(),
            value,
            category: String(f.get("category")),
            titleRu: String(f.get("titleRu")),
            unit: String(f.get("unit")),
            note: String(f.get("note")),
          });
        }}
      >
        <div className="adm-row">
          <label className="nav-field">
            {t.key}
            <input name="key" required maxLength={80} placeholder="tax.ipn.rate" />
          </label>
          <label className="nav-field">
            {t.category}
            <select name="category" defaultValue="other">
              {["tax", "rate", "liquidity", "threshold", "other"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label className="nav-field">
            {t.title2}
            <input name="titleRu" maxLength={200} />
          </label>
          <label className="nav-field">
            {t.unit}
            <input name="unit" maxLength={30} />
          </label>
        </div>
        <label className="nav-field">
          {t.value}
          <textarea className="adm-json" name="value" required defaultValue="null" />
        </label>
        <label className="nav-field">
          {t.note}
          <input name="note" maxLength={300} />
        </label>
        <button className="nav-primary" disabled={save.isPending}>
          {t.save}
        </button>
        {bad && (
          <span className="nav-field-error" role="alert">
            {bad}
          </span>
        )}
      </form>
      <FormError error={vars.error || save.error} />
      {vars.data && vars.data.length === 0 && <p className="nav-small">{t.noVars}</p>}
      <div className="adm-scroll">
        <table className="adm-table">
          <thead>
            <tr>
              <th>{t.key}</th>
              <th>{t.category}</th>
              <th>{t.value}</th>
              <th>{t.version}</th>
              <th>{t.changed}</th>
            </tr>
          </thead>
          <tbody>
            {(vars.data ?? []).map((v) => (
              <tr key={v.key}>
                <td>
                  <span className="adm-mono">{v.key}</span>
                  <br />
                  <small>
                    {v.titleRu}
                    {v.unit ? `, ${v.unit}` : ""}
                  </small>
                </td>
                <td>{v.category}</td>
                <td className="adm-mono">{JSON.stringify(v.value)}</td>
                <td>
                  <button
                    className="nav-text-button"
                    onClick={() => setOpen(open === v.key ? null : v.key)}
                  >
                    v{v.version} · {t.history}
                  </button>
                  {open === v.key && (
                    <ul className="adm-list">
                      {(history.data ?? []).map((h) => (
                        <li key={h.version}>
                          v{h.version}: <span className="adm-mono">{JSON.stringify(h.value)}</span>{" "}
                          · {when(h.changedAt)}
                          {h.note ? ` · ${h.note}` : ""}
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
                <td>{when(v.updatedAt)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function ReportView({ r }: { r: ScenarioReport }) {
  const bad = r.items.filter((i) => i.errors.length || i.warnings.length);
  return (
    <div role="status">
      {r.fileError ? (
        <p className="nav-field-error">{r.fileError}</p>
      ) : (
        <p>{t.report(r.total, r.valid)}</p>
      )}
      {r.saved === true && <p>{t.saved(r.created ?? 0, r.updated ?? 0)}</p>}
      {r.saved === false && <p className="nav-field-error">{t.notSaved}</p>}
      {bad.map((i) => (
        <div key={i.index}>
          <strong>
            #{i.index + 1} {i.id ?? ""}
          </strong>
          {i.errors.length > 0 && (
            <ul className="adm-list">
              {i.errors.map((e, n) => (
                <li key={n} className="nav-field-error">
                  <span className="adm-mono">{e.path || "—"}</span>: {e.message}
                </li>
              ))}
            </ul>
          )}
          {i.warnings.length > 0 && (
            <ul className="adm-list">
              {i.warnings.map((e, n) => (
                <li key={n}>
                  <span className="adm-mono">{e.path}</span>: {e.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

function Scenarios() {
  const qc = useQueryClient();
  const rows = useQuery({ queryKey: ["admin", "scenarios"], queryFn: adminApi.scenarios });
  const [file, setFile] = useState<File | null>(null);
  const [skip, setSkip] = useState(false);
  const [report, setReport] = useState<ScenarioReport | null>(null);
  const check = useMutation({
    mutationFn: (f: File) => adminApi.validateScenarios(f),
    onSuccess: setReport,
  });
  const save = useMutation({
    mutationFn: (f: File) => adminApi.importScenarios(f, skip),
    onSuccess: (r) => {
      setReport(r);
      qc.invalidateQueries({ queryKey: ["admin", "scenarios"] });
    },
  });
  const toggle = useMutation({
    mutationFn: (v: { id: string; active: boolean }) => adminApi.setScenarioActive(v.id, v.active),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "scenarios"] }),
  });
  return (
    <Panel title={t.tabs.scenarios}>
      <p className="nav-small">{t.scnText}</p>
      <div className="adm-row">
        <input
          type="file"
          accept="application/json,.json"
          aria-label="JSON"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setReport(null);
          }}
        />
        <button
          className="nav-secondary"
          disabled={!file || check.isPending}
          onClick={() => file && check.mutate(file)}
        >
          {t.check}
        </button>
        <button
          className="nav-primary"
          disabled={!file || save.isPending}
          onClick={() => file && save.mutate(file)}
        >
          {t.import}
        </button>
      </div>
      <label className="nav-checkbox">
        <input type="checkbox" checked={skip} onChange={(e) => setSkip(e.target.checked)} />{" "}
        {t.skipInvalid}
      </label>
      {report && <ReportView r={report} />}
      <FormError error={check.error || save.error || toggle.error || rows.error} />
      <div className="adm-scroll">
        <table className="adm-table">
          <tbody>
            {(rows.data ?? []).map((s) => (
              <tr key={s.id}>
                <td>
                  <span className="adm-mono">{s.id}</span>
                  <br />
                  <small>{s.titleRu}</small>
                </td>
                <td>
                  {s.kind} · {s.category}
                </td>
                <td>v{s.version}</td>
                <td>
                  {s.active ? t.active2 : "—"}{" "}
                  <button
                    className="nav-text-button"
                    onClick={() => toggle.mutate({ id: s.id, active: !s.active })}
                  >
                    {s.active ? t.off : t.on}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function Audit() {
  const rows = useQuery({ queryKey: ["admin", "audit"], queryFn: adminApi.audit });
  return (
    <Panel title={t.tabs.audit}>
      {rows.data?.length === 0 && <p className="nav-small">{t.auditEmpty}</p>}
      <div className="adm-scroll">
        <table className="adm-table">
          <thead>
            <tr>
              <th>{t.colWhen}</th>
              <th>{t.colWho}</th>
              <th>{t.colAction}</th>
              <th>{t.colSubject}</th>
              <th>{t.colDetail}</th>
            </tr>
          </thead>
          <tbody>
            {(rows.data ?? []).map((r) => (
              <tr key={r.id}>
                <td>{when(r.at)}</td>
                <td>
                  #{r.actorId} · {rolesRu.roles[r.actorRole] ?? r.actorRole}
                </td>
                <td className="adm-mono">{r.action}</td>
                <td>{r.subjectId ? `#${r.subjectId}` : "—"}</td>
                <td>{r.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <FormError error={rows.error} />
    </Panel>
  );
}
