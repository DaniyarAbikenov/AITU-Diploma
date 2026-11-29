import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Download, LogOut, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import { ru } from "@/i18n/ru";
import { changePassword, signOut } from "@/lib/auth";
import { Panel } from "../shared";
import { FormError } from "./forms";
import { confirmed } from "./hooks";

const t = ru.privacy;

/** Export of the user's data and the right to erasure (previously in the old settings page). */
export function PrivacyPanel({ email }: { email: string }) {
  const qc = useQueryClient();
  const [form, setForm] = useState<"password" | "delete" | null>(null);
  const leave = async () => {
    await signOut();
    qc.clear();
    window.location.href = "/";
  };
  const exportJson = useMutation({
    mutationFn: async () => {
      const [transactions, goals, accounts, obligations, income, planned] = await Promise.all([
        api.transactions(),
        api.goals(),
        api.accounts(),
        api.obligations(),
        api.income(),
        api.planned(),
      ]);
      const blob = new Blob(
        [JSON.stringify({ accounts, transactions, obligations, income, planned, goals }, null, 2)],
        { type: "application/json" },
      );
      const url = URL.createObjectURL(blob);
      Object.assign(document.createElement("a"), {
        href: url,
        download: "navigator-export.json",
      }).click();
      URL.revokeObjectURL(url);
    },
  });
  const wipe = useMutation({
    mutationFn: api.deleteAllData,
    onSuccess: leave,
  });
  const removeAccount = useMutation({ mutationFn: api.deleteAccount, onSuccess: leave });
  const password = useMutation({
    mutationFn: (v: { current: string; next: string }) => changePassword(v.current, v.next),
    onSuccess: () => setForm(null),
  });
  return (
    <Panel title={t.title}>
      <p className="nav-small">{t.email(email)}</p>
      <p className="nav-small">{t.text}</p>
      <div className="nav-actions">
        <button
          className="nav-secondary"
          disabled={exportJson.isPending}
          onClick={() => exportJson.mutate()}
        >
          <Download size={16} /> {t.export}
        </button>
        <button
          className="nav-secondary nav-danger"
          disabled={wipe.isPending}
          onClick={() => confirmed(t.wipeConfirm) && wipe.mutate()}
        >
          <Trash2 size={16} /> {t.wipe}
        </button>
        <button className="nav-text-button" onClick={leave}>
          <LogOut size={16} /> {t.logout}
        </button>
      </div>
      <div className="nav-actions">
        <button
          className="nav-text-button"
          onClick={() => setForm(form === "password" ? null : "password")}
        >
          {t.changePassword}
        </button>
        <button
          className="nav-text-button"
          onClick={() => setForm(form === "delete" ? null : "delete")}
        >
          {t.deleteAccount}
        </button>
      </div>
      {form && (
        <form
          className="nav-form"
          key={form}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            const current = String(f.get("current"));
            if (form === "password") password.mutate({ current, next: String(f.get("next")) });
            else if (confirmed(t.deleteConfirm)) removeAccount.mutate(current);
          }}
        >
          {form === "delete" && <p className="nav-small">{t.deleteText}</p>}
          <label className="nav-field">
            {t.currentPassword}
            <input
              name="current"
              type="password"
              required
              maxLength={128}
              autoComplete="current-password"
            />
          </label>
          {form === "password" && (
            <label className="nav-field">
              {t.newPassword}
              <input
                name="next"
                type="password"
                required
                minLength={10}
                maxLength={128}
                autoComplete="new-password"
              />
            </label>
          )}
          <button
            className={form === "delete" ? "nav-secondary nav-danger" : "nav-primary"}
            disabled={password.isPending || removeAccount.isPending}
          >
            {form === "delete" ? t.deleteAccount : ru.common.save}
          </button>
        </form>
      )}
      {password.isSuccess && <p className="nav-small">{t.passwordChanged}</p>}
      <FormError error={exportJson.error || wipe.error || password.error || removeAccount.error} />
    </Panel>
  );
}
