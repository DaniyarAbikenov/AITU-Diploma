import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi } from "@/api/admin";
import { Panel } from "@/components/navigator/shared";
import { FormError } from "@/components/navigator/live/forms";
import { rolesRu } from "@/i18n/ru-admin";
import { startImpersonation, useSession } from "@/lib/auth";

const t = rolesRu.admin;
const when = (iso: string) => new Date(iso).toLocaleString("ru-RU");

/** One user for the administrator: accounts, imports, password, sessions, signing in as them, erasure. */
export function UserCardPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const me = useSession()?.user.id;
  const card = useQuery({ queryKey: ["admin", "card", id], queryFn: () => adminApi.userCard(id) });
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin"] });
  const reset = useMutation({
    mutationFn: () => adminApi.setPassword(id, password),
    onSuccess: () => {
      setPassword("");
      refresh();
    },
  });
  const end = useMutation({ mutationFn: () => adminApi.endSessions(id), onSuccess: refresh });
  const enter = useMutation({
    mutationFn: () => adminApi.impersonate(id),
    onSuccess: (s) => {
      startImpersonation(s);
      window.location.assign(s.user.role === "observer" ? "/observer" : "/navigator?mode=live");
    },
  });
  const erase = useMutation({
    mutationFn: () => adminApi.eraseData(id, confirm),
    onSuccess: () => {
      setConfirm("");
      refresh();
    },
  });
  const data = card.data;
  if (!data) return <FormError error={card.error} />;
  const { user } = data;
  const self = String(user.id) === String(me);
  return (
    <Panel
      title={t.card(user.email)}
      action={
        <button className="nav-text-button" onClick={onClose}>
          {t.close}
        </button>
      }
    >
      <p className="nav-small">{t.sessions(data.sessions)}</p>

      <h3>{t.accounts}</h3>
      {data.accounts.length === 0 && <p className="nav-small">{t.noAccounts}</p>}
      <ul className="adm-list">
        {data.accounts.map((a) => (
          <li key={a.id}>
            {a.bank} · {a.name}
            {a.numberMask ? ` · ${a.numberMask}` : ""} · {a.currency} · {t.colOps.toLowerCase()}:{" "}
            {a.operations}
            {a.confirmed ? "" : ` · ${t.unconfirmed}`}
          </li>
        ))}
      </ul>

      <h3>{t.imports}</h3>
      {data.imports.length === 0 && <p className="nav-small">{t.noImports}</p>}
      <ul className="adm-list">
        {data.imports.map((i, n) => (
          <li key={n}>
            {when(i.at)} · {i.bank} · {i.status} · {i.parsed} / {t.review.toLowerCase()}{" "}
            {i.needsReview}
          </li>
        ))}
      </ul>
      {data.failedImports.length > 0 && (
        <p className="nav-small">
          {t.failedAt}: {data.failedImports.map(when).join("; ")}
        </p>
      )}

      {!self && (
        <>
          <h3>{t.password}</h3>
          <form
            className="adm-row"
            onSubmit={(e) => {
              e.preventDefault();
              reset.mutate();
            }}
          >
            <label className="nav-field">
              {t.passwordNew}
              <input
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                maxLength={200}
              />
            </label>
            <button className="nav-secondary" disabled={reset.isPending}>
              {t.passwordSet}
            </button>
            <button
              type="button"
              className="nav-secondary"
              disabled={end.isPending}
              onClick={() => end.mutate()}
            >
              {t.endSessions}
            </button>
          </form>
          {reset.data && <p role="status">{t.passwordDone}</p>}
          {reset.data?.temporary && (
            <p role="status">
              {t.temporary} <code className="adm-mono">{reset.data.temporary}</code>
            </p>
          )}
          {end.isSuccess && <p role="status">{t.ended}</p>}
        </>
      )}

      {!self && user.role !== "admin" && (
        <>
          <h3>{t.impersonate}</h3>
          <p className="nav-small">{t.impersonateText}</p>
          <button
            className="nav-primary"
            disabled={!user.isActive || enter.isPending}
            onClick={() => enter.mutate()}
          >
            {t.impersonate}
          </button>

          <h3>{t.erase}</h3>
          <p className="nav-small">{t.eraseText}</p>
          <div className="adm-row">
            <label className="nav-field">
              {t.colEmail}
              <input value={confirm} onChange={(e) => setConfirm(e.target.value)} maxLength={255} />
            </label>
            <button
              className="nav-secondary"
              disabled={confirm.trim().toLowerCase() !== user.email || erase.isPending}
              onClick={() => erase.mutate()}
            >
              {t.eraseButton}
            </button>
          </div>
          {erase.isSuccess && <p role="status">{t.erased}</p>}
        </>
      )}
      <FormError error={reset.error || end.error || enter.error || erase.error} />
    </Panel>
  );
}
