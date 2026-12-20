import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { adminApi } from "@/shared/api/admin";
import { q } from "@/shared/api/client";
import { rolesRu } from "@/shared/i18n/ru-admin";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms/forms";
import { Select } from "@/shared/ui/select";

const t = rolesRu.sharing;

/** The owner gives an observer access to chosen accounts and can take it back. */
export function SharingPanel() {
  const qc = useQueryClient();
  const accounts = useQuery(q.accounts);
  const shares = useQuery({ queryKey: ["shares"], queryFn: adminApi.shares });
  const refresh = () => qc.invalidateQueries({ queryKey: ["shares"] });
  const give = useMutation({
    mutationFn: (v: { accountId: number; email: string }) => adminApi.share(v.accountId, v.email),
    onSuccess: refresh,
  });
  const revoke = useMutation({ mutationFn: adminApi.revoke, onSuccess: refresh });
  if (!accounts.data) return null;
  return (
    <Panel title={t.title}>
      <p className="nav-small">{t.text}</p>
      {accounts.data.length === 0 ? (
        <p className="nav-small">{t.noAccounts}</p>
      ) : (
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            give.mutate({
              accountId: Number(f.get("account")),
              email: String(f.get("email")).trim(),
            });
          }}
        >
          <label className="nav-field">
            {t.account}
            <Select name="account">
              {accounts.data.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.bank} · {a.name}
                </option>
              ))}
            </Select>
          </label>
          <label className="nav-field">
            {t.email}
            <input name="email" type="email" required maxLength={254} />
          </label>
          <button className="nav-primary" disabled={give.isPending}>
            {t.give}
          </button>
        </form>
      )}
      {shares.data?.length === 0 && <p className="nav-small">{t.none}</p>}
      <ul className="adm-list">
        {(shares.data ?? []).map((s) => (
          <li key={s.id}>
            {s.accountName} → {s.observerEmail}{" "}
            <button className="nav-text-button" onClick={() => revoke.mutate(s.id)}>
              {t.revoke}
            </button>
          </li>
        ))}
      </ul>
      <FormError error={give.error || revoke.error || shares.error} />
    </Panel>
  );
}

/** Entry to the admin panel for staff only (the server checks the role for every request anyway). */
export function StaffLink({ role }: { role?: string }) {
  if (role !== "admin" && role !== "operator") return null;
  return (
    <Panel title={rolesRu.admin.title}>
      <a className="nav-secondary" href="/admin">
        {rolesRu.admin.title}
      </a>
    </Panel>
  );
}
