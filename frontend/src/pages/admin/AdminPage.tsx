import { useState } from "react";
import { formatDateTime as when } from "@/shared/lib/format";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, type AuditFilter, type Role, type ScenarioReport } from "@/shared/api/admin";
import { crmApi } from "@/shared/api/support";
import { askConfirm } from "@/shared/ui/confirm-dialog";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { rolesRu } from "@/shared/i18n/ru-admin";
import { useSession } from "@/shared/lib/auth";
import { DashboardTab } from "./DashboardTab";
import { ErrorsTab } from "./ErrorsTab";
import { ProblemsTab } from "./ProblemsTab";
import { SupportTab } from "./SupportTab";
import { FeaturesTab } from "./FeaturesTab";
import { MailTab } from "./MailTab";
import { MerchantDefaultsTab } from "./MerchantDefaultsTab";
import { Monitor } from "./Monitor";
import { UserCardPanel } from "./UserCardPanel";
import "./admin.css";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";
import { FileInput } from "@/shared/ui/file-input";

const t = rolesRu.admin;
const TABS = [
  "dashboard",
  "support",
  "problems",
  "users",
  "features",
  "merchants",
  "monitor",
  "errors",
  "mail",
  "audit",
  "vars",
  "scenarios",
] as const;
type Tab = (typeof TABS)[number];
const ROLES: Role[] = ["user", "observer", "operator", "admin"];

export function AdminPage() {
  const session = useSession();
  const role = session?.user.role;
  const [chosen, setTab] = useState<Tab>("dashboard");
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
  const tab: Tab = (tabs as readonly Tab[]).includes(chosen) ? chosen : "users";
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
      {tab === "dashboard" && role === "admin" && <DashboardTab />}
      {tab === "support" && role === "admin" && <SupportTab />}
      {tab === "problems" && role === "admin" && <ProblemsTab />}
      {tab === "users" && <Users admin={role === "admin"} />}
      {tab === "monitor" && role === "admin" && <Monitor />}
      {tab === "errors" && role === "admin" && <ErrorsTab />}
      {tab === "features" && role === "admin" && <FeaturesTab />}
      {tab === "merchants" && role === "admin" && <MerchantDefaultsTab />}
      {tab === "mail" && role === "admin" && <MailTab />}
      {tab === "vars" && role === "admin" && <Variables />}
      {tab === "scenarios" && role === "admin" && <Scenarios />}
      {tab === "audit" && role === "admin" && <Audit />}
    </div>
  );
}

function Users({ admin }: { admin: boolean }) {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [deleted, setDeleted] = useState(false);
  const users = useQuery({
    queryKey: ["admin", "users", search, deleted],
    queryFn: () => (deleted ? crmApi.deletedUsers() : adminApi.users(search)),
  });
  const removal = useMutation({
    mutationFn: (v: { id: number; restore: boolean }) =>
      v.restore ? crmApi.restoreUser(v.id) : crmApi.deleteUser(v.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  const patch = useMutation({
    mutationFn: (v: { id: number; role?: Role; isActive?: boolean }) => adminApi.patchUser(v.id, v),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <>
      <Panel title={t.tabs.users}>
        {!admin && <p className="nav-small">{t.readOnly}</p>}
        <label className="nav-field">
          {t.search}
          <input value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} />
        </label>
        {admin && <p className="nav-small">{t.roleNote}</p>}
        {admin && (
          <button className="nav-text-button" onClick={() => setDeleted((v) => !v)}>
            {deleted ? t.liveList : t.deletedList}
          </button>
        )}
        <div className="adm-scroll">
          <table className="adm-table">
            <thead>
              <tr>
                <th>{t.colEmail}</th>
                <th>{t.colName}</th>
                <th>{t.colRole}</th>
                <th>{t.colState}</th>
                <th>{t.colSeen}</th>
                <th>{t.colOps}</th>
                {admin && <th />}
              </tr>
            </thead>
            <tbody>
              {(users.data ?? []).map((u) => (
                <tr key={u.id}>
                  <td>{u.email}</td>
                  <td>{u.name}</td>
                  <td>
                    {admin ? (
                      <Select
                        value={u.role}
                        aria-label={t.colRole}
                        onChange={(e) => patch.mutate({ id: u.id, role: e.target.value as Role })}
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {rolesRu.roles[r]}
                          </option>
                        ))}
                      </Select>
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
                  <td>{u.lastSeenAt ? when(u.lastSeenAt) : t.never}</td>
                  <td>{u.operations}</td>
                  {admin && (
                    <td>
                      <button className="nav-text-button" onClick={() => setOpen(u.id)}>
                        {t.open}
                      </button>{" "}
                      {u.deletedAt ? (
                        <button
                          className="nav-text-button"
                          onClick={() => removal.mutate({ id: u.id, restore: true })}
                        >
                          {t.restoreUser}
                        </button>
                      ) : (
                        u.role !== "admin" && (
                          <button
                            className="nav-text-button"
                            onClick={async () => {
                              if (await askConfirm(t.deleteConfirm(u.email)))
                                removal.mutate({ id: u.id, restore: false });
                            }}
                          >
                            {t.deleteUser}
                          </button>
                        )
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <FormError error={users.error || patch.error || removal.error} />
      </Panel>
      {admin && open !== null && (
        <UserCardPanel key={open} id={open} onClose={() => setOpen(null)} />
      )}
    </>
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
      {vars.data?.some((v) => v.key === "assistant.llm") && (
        <label className="nav-checkbox">
          <input
            type="checkbox"
            checked={!!vars.data.find((v) => v.key === "assistant.llm")?.value}
            disabled={save.isPending}
            onChange={(e) =>
              save.mutate({
                key: "assistant.llm",
                value: e.target.checked ? 1 : 0,
                category: "other",
                titleRu: "",
                unit: "",
                note: "",
              })
            }
          />
          {t.assistantModel}
        </label>
      )}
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
            <Select name="category" defaultValue="other">
              {["tax", "rate", "liquidity", "threshold", "other"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </Select>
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
        <FileInput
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
  const [filter, setFilter] = useState<AuditFilter>({});
  const users = useQuery({ queryKey: ["admin", "users", ""], queryFn: () => adminApi.users() });
  const actions = useQuery({ queryKey: ["admin", "actions"], queryFn: adminApi.auditActions });
  const rows = useQuery({
    queryKey: ["admin", "audit", filter],
    queryFn: () => adminApi.audit(filter),
  });
  const download = useMutation({ mutationFn: () => adminApi.exportAudit(filter) });
  const set = (k: keyof AuditFilter, v: string) => setFilter((f) => ({ ...f, [k]: v }));
  const who = (id: number | null, email: string | null) => email ?? (id ? `#${id}` : "—");
  return (
    <Panel title={t.tabs.audit}>
      <div className="adm-row">
        <label className="nav-field">
          {t.colUser}
          <Select value={filter.user ?? ""} onChange={(e) => set("user", e.target.value)}>
            <option value="">{t.allUsers}</option>
            {(users.data ?? []).map((u) => (
              <option key={u.id} value={u.id}>
                {u.email}
              </option>
            ))}
          </Select>
        </label>
        <label className="nav-field">
          {t.colAction}
          <Select value={filter.action ?? ""} onChange={(e) => set("action", e.target.value)}>
            <option value="">{t.allActions}</option>
            {(actions.data ?? []).map((a) => (
              <option key={a} value={a}>
                {t.actions[a] ?? a}
              </option>
            ))}
          </Select>
        </label>
        <label className="nav-field">
          {t.from}
          <DateInput presets="past" onValueChange={(v) => set("date_from", v)} />
        </label>
        <label className="nav-field">
          {t.to}
          <DateInput presets="past" onValueChange={(v) => set("date_to", v)} />
        </label>
        <button
          className="nav-secondary"
          disabled={download.isPending}
          onClick={() => download.mutate()}
        >
          {t.exportCsv}
        </button>
      </div>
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
                  {r.impersonatorId && `${t.asUser(who(r.impersonatorId, r.impersonatorEmail))} `}
                  {who(r.actorId, r.actorEmail)}
                </td>
                <td>{t.actions[r.action] ?? r.action}</td>
                <td>{r.subjectId ? who(r.subjectId, r.subjectEmail) : "—"}</td>
                <td>{r.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <FormError error={rows.error || download.error} />
    </Panel>
  );
}
