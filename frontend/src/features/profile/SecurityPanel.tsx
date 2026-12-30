import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, LogOut } from "lucide-react";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { changePassword, signOut } from "@/shared/lib/auth";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { confirmed } from "@/shared/ui/hooks";
import { AddEmailPanel } from "./AddEmailPanel";
import { IdentitiesPanel } from "./IdentitiesPanel";
import { SessionsPanel } from "./SessionsPanel";
import { McpPanel } from "./McpPanel";
import { PasskeyPanel } from "./PasskeyPanel";
import { TelegramPanel } from "./TelegramPanel";
import { PrivacyPanel } from "./PrivacyPanel";

const t = ru.privacy;

/**
 * Everything about who can get in, in one block of the profile: the password, leaving this device, access of other
 * people to chosen accounts, and the deletion of the account. The block has its own address: /navigator?tab=profile#security.
 */
export function SecurityPanel({
  email,
  emailVerified = true,
  part = "access",
}: {
  email: string;
  emailVerified?: boolean;
  /** "access": who gets in; "data": what is kept about the person and its deletion (design v2: a tab of its own). */
  part?: "access" | "data";
}) {
  const qc = useQueryClient();
  const [form, setForm] = useState<"password" | "delete" | null>(null);
  const leave = async () => {
    await signOut();
    qc.clear();
    window.location.href = "/";
  };
  const password = useMutation({
    mutationFn: (v: { current: string; next: string }) => changePassword(v.current, v.next),
    onSuccess: () => {
      setForm(null);
      // the other ways in are closed with the old password: the panels of this page show it at once
      for (const key of ["identities", "passkeys", "telegram", "mcp"])
        void qc.invalidateQueries({ queryKey: [key] });
    },
  });
  const removeAccount = useMutation({ mutationFn: api.deleteAccount, onSuccess: leave });
  const mailOn = useQuery(q.siteState).data?.mail;
  const resend = useMutation({ mutationFn: api.sendEmailConfirmation });
  const accountForm = (
    <form
      className="nav-form"
      key={form}
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const current = String(f.get("current"));
        if (form === "password") password.mutate({ current, next: String(f.get("next")) });
        else if (await confirmed(t.deleteConfirm)) removeAccount.mutate(current);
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
  );
  if (part === "data") {
    return (
      <section id="data" aria-labelledby="data-title" className="nav-security">
        <h2 id="data-title" className="sr-only">
          {ru.prof.tabs.data}
        </h2>
        <PrivacyPanel email={email} />
        <Panel title={t.dangerTitle}>
          <p className="nav-small">{t.deleteText}</p>
          <button
            className="nav-secondary nav-danger"
            aria-expanded={form === "delete"}
            onClick={() => setForm(form === "delete" ? null : "delete")}
          >
            {t.deleteAccount}
          </button>
          {form === "delete" && accountForm}
          <FormError error={removeAccount.error} />
        </Panel>
      </section>
    );
  }
  return (
    <section id="security" aria-labelledby="security-title" className="nav-security">
      {/* the tab above already says it: kept for screen readers */}
      <h2 id="security-title" className="sr-only">
        {t.securityTitle}
      </h2>
      <Panel title={t.signInTitle}>
        <p className="nav-small">{t.signInText}</p>
        <div className="nav-actions">
          <button
            className="nav-secondary"
            aria-expanded={form === "password"}
            onClick={() => setForm(form === "password" ? null : "password")}
          >
            <KeyRound size={16} /> {t.changePassword}
          </button>
          <button className="nav-secondary" onClick={leave}>
            <LogOut size={16} /> {t.logout}
          </button>
        </div>
        {part === "access" && form === "password" && accountForm}
        {password.isSuccess && <p className="nav-small">{t.passwordChanged}</p>}
        <FormError error={password.error || removeAccount.error} />
      </Panel>
      {mailOn && email.endsWith(".invalid") && <AddEmailPanel />}
      {!emailVerified && mailOn && !email.endsWith(".invalid") && (
        <Panel title={t.emailUnverifiedTitle}>
          <p className="nav-small">{t.emailUnverifiedText}</p>
          <div className="nav-actions">
            <button
              className="nav-secondary"
              disabled={resend.isPending || resend.isSuccess}
              onClick={() => resend.mutate()}
            >
              {t.emailResend}
            </button>
          </div>
          {resend.isSuccess && <p className="nav-small">{t.emailResent}</p>}
          <FormError error={resend.error} />
        </Panel>
      )}
      <SessionsPanel />
      <IdentitiesPanel />
      <PasskeyPanel />
      <TelegramPanel />
      <McpPanel />
      {/* «Доступ наблюдателям» is hidden from the profile (2026-12-16). The server, the observer role and the page stay;
          to offer it again, render <SharingPanel /> from "./SharingPanel" here. */}
    </section>
  );
}
