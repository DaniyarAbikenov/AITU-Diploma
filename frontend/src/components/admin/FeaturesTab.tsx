import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi, type AdminFeature, type FeatureState } from "@/api/admin";
import { FormError } from "@/components/navigator/live/forms";
import { Panel } from "@/components/navigator/shared";
import {
  Dialog,
  DialogActions,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import { rolesRu } from "@/i18n/ru-admin";

const t = rolesRu.admin.feat;
const KEY = ["admin", "features"];
const when = (iso: string) => new Date(iso).toLocaleString("ru-RU");

function stateWords(f: AdminFeature) {
  if (f.choices.length) return f.choices.find((c) => c.id === f.state.choice)?.title ?? "";
  if (!f.state.on) return t.off;
  return f.hasAudience ? `${t.on} ${t.to[f.state.audience]}` : t.on;
}

/** Every switchable function of the site. The list comes from the server (backend/app/features.py). */
export function FeaturesTab() {
  const list = useQuery({ queryKey: KEY, queryFn: adminApi.features });
  const [edit, setEdit] = useState<{ f: AdminFeature; state: FeatureState } | null>(null);
  const [history, setHistory] = useState<AdminFeature | null>(null);
  const all = list.data ?? [];
  const groups = [...new Set(all.map((f) => f.group))];
  return (
    <>
      <p className="nav-small">{t.hint}</p>
      <FormError error={list.error} />
      {groups.map((g) => {
        const rows = all.filter((f) => f.group === g);
        return (
          <Panel key={g} title={rows[0].groupTitle}>
            <ul className="adm-features">
              {rows.map((f) => (
                <li key={f.key}>
                  <div>
                    <strong>{f.title}</strong>
                    {f.about && <p className="nav-small">{f.about}</p>}
                    {f.state.text && <p className="adm-feature-text">«{f.state.text}»</p>}
                    <p className="nav-small">
                      {stateWords(f)}
                      {f.updatedAt && `. ${t.changed(when(f.updatedAt), f.updatedBy)}`}
                    </p>
                  </div>
                  <div className="adm-row">
                    {!f.choices.length && (
                      <button
                        type="button"
                        className="nav-secondary"
                        aria-label={`${f.state.on ? t.turnOff : t.turnOn}: ${f.title}`}
                        onClick={() => setEdit({ f, state: { ...f.state, on: !f.state.on } })}
                      >
                        {f.state.on ? t.turnOff : t.turnOn}
                      </button>
                    )}
                    {(f.hasAudience || f.hasText || f.choices.length > 0) && (
                      <button
                        type="button"
                        className="nav-secondary"
                        aria-label={`${t.edit}: ${f.title}`}
                        onClick={() => setEdit({ f, state: f.state })}
                      >
                        {t.edit}
                      </button>
                    )}
                    <button
                      type="button"
                      className="nav-text-button"
                      aria-label={`${t.history}: ${f.title}`}
                      onClick={() => setHistory(f)}
                    >
                      {t.history}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </Panel>
        );
      })}
      {edit && <EditDialog f={edit.f} initial={edit.state} onClose={() => setEdit(null)} />}
      {history && <HistoryDialog f={history} onClose={() => setHistory(null)} />}
    </>
  );
}

/** The answer of a change is the whole list; what the administrator's own pages show is asked again. */
function useSaved(onClose: () => void) {
  const qc = useQueryClient();
  return (list: AdminFeature[]) => {
    qc.setQueryData(KEY, list);
    for (const key of [["features"], ["siteState"], ["admin", "feature-versions"]])
      void qc.invalidateQueries({ queryKey: key });
    onClose();
  };
}

function Password({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <label className="nav-field">
      {t.password}
      <input
        type="password"
        autoComplete="current-password"
        required
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
      <span className="nav-small">{t.passwordWhy}</span>
    </label>
  );
}

function EditDialog({
  f,
  initial,
  onClose,
}: {
  f: AdminFeature;
  initial: FeatureState;
  onClose: () => void;
}) {
  const [state, setState] = useState(initial);
  const [users, setUsers] = useState(initial.users.join("\n"));
  const [password, setPassword] = useState("");
  const saved = useSaved(onClose);
  const save = useMutation({
    mutationFn: () =>
      adminApi.setFeature(f.key, {
        ...state,
        users: state.audience === "users" ? users.split(/[\s,;]+/).filter(Boolean) : [],
        version: f.version,
        ...(f.risky && { password }),
      }),
    onSuccess: saved,
  });
  const put = (p: Partial<FeatureState>) => setState((s) => ({ ...s, ...p }));
  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="navigator nav-dialog" aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle>{f.title}</DialogTitle>
        </DialogHeader>
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          {f.about && <p className="nav-small">{f.about}</p>}
          {f.choices.length > 0 ? (
            <fieldset className="adm-choices">
              <legend>{f.title}</legend>
              {f.choices.map((c) => (
                <label key={c.id}>
                  <input
                    type="radio"
                    name="choice"
                    checked={state.choice === c.id}
                    onChange={() => put({ choice: c.id })}
                  />
                  {c.title}
                </label>
              ))}
            </fieldset>
          ) : (
            <label className="adm-check">
              <input
                type="checkbox"
                checked={state.on}
                onChange={(e) => put({ on: e.target.checked })}
              />
              {t.on}
            </label>
          )}
          {f.hasAudience && state.on && (
            <label className="nav-field">
              {t.audience}
              <Select
                value={state.audience}
                onChange={(e) => put({ audience: e.target.value as FeatureState["audience"] })}
              >
                <option value="all">{t.to.all}</option>
                <option value="admins">{t.to.admins}</option>
                <option value="users">{t.to.users}</option>
              </Select>
            </label>
          )}
          {f.hasAudience && state.on && state.audience === "users" && (
            <label className="nav-field">
              {t.users}
              <textarea rows={4} value={users} onChange={(e) => setUsers(e.target.value)} />
            </label>
          )}
          {f.hasText && (
            <label className="nav-field">
              {t.text}
              <textarea
                rows={3}
                maxLength={500}
                value={state.text}
                onChange={(e) => put({ text: e.target.value })}
              />
            </label>
          )}
          {f.risky && <Password value={password} onChange={setPassword} />}
          <FormError error={save.error} />
          <DialogActions>
            <button type="button" className="nav-secondary" onClick={onClose}>
              {t.cancel}
            </button>
            <button type="submit" className="nav-primary" disabled={save.isPending}>
              {t.save}
            </button>
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function HistoryDialog({ f, onClose }: { f: AdminFeature; onClose: () => void }) {
  const versions = useQuery({
    queryKey: ["admin", "feature-versions", f.key],
    queryFn: () => adminApi.featureVersions(f.key),
  });
  const [password, setPassword] = useState("");
  const saved = useSaved(onClose);
  const back = useMutation({
    mutationFn: (to: number) =>
      adminApi.rollbackFeature(f.key, { to, version: f.version, ...(f.risky && { password }) }),
    onSuccess: saved,
  });
  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="navigator nav-dialog" aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle>
            {t.history}: {f.title}
          </DialogTitle>
        </DialogHeader>
        {versions.data?.length === 0 && <p>{t.noHistory}</p>}
        {f.risky && (versions.data?.length ?? 0) > 1 && (
          <Password value={password} onChange={setPassword} />
        )}
        <ul className="adm-features">
          {(versions.data ?? []).map((v) => (
            <li key={v.version}>
              <div>
                <strong>{v.words}</strong>
                {v.text && <p className="adm-feature-text">«{v.text}»</p>}
                <p className="nav-small">
                  {[t.version(v.version), when(v.changedAt), v.changedBy, v.note]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              {v.version === f.version ? (
                <span className="nav-small">{t.now}</span>
              ) : (
                <button
                  type="button"
                  className="nav-secondary"
                  disabled={back.isPending || (f.risky && !password)}
                  onClick={() => back.mutate(v.version)}
                >
                  {t.back}
                </button>
              )}
            </li>
          ))}
        </ul>
        <FormError error={versions.error || back.error} />
      </DialogContent>
    </Dialog>
  );
}
