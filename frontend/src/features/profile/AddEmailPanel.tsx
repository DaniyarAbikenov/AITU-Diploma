import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";

const t = ru.privacy;

/** A Telegram account has no e-mail yet: a code to the typed address proves it, then it becomes the account's address. */
export function AddEmailPanel() {
  const [sent, setSent] = useState(false);
  const ask = useMutation({ mutationFn: api.addEmail, onSuccess: () => setSent(true) });
  const verify = useMutation({
    mutationFn: api.verifyAddedEmail,
    onSuccess: () => window.location.reload(),
  });
  return (
    <Panel title={t.addEmailTitle}>
      <p className="nav-small">{t.addEmailText}</p>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          if (sent) verify.mutate(String(f.get("code")));
          else ask.mutate(String(f.get("email")).trim());
        }}
      >
        <label className="nav-field">
          {ru.pub.email}
          <input name="email" type="email" required autoComplete="email" readOnly={sent} />
        </label>
        {sent && (
          <label className="nav-field">
            {t.addEmailCode}
            <input
              name="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              maxLength={6}
              required
            />
          </label>
        )}
        <FormError error={ask.error || verify.error} />
        <button className="nav-primary" disabled={ask.isPending || verify.isPending}>
          {sent ? t.addEmailConfirm : t.addEmailSend}
        </button>
      </form>
    </Panel>
  );
}
