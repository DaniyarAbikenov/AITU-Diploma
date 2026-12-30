import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { PublicFrame } from "@/widgets/shell";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { FormError } from "@/features/forms";
import { NOINDEX } from "@/shared/lib/seo";

export const Route = createFileRoute("/forgot-password")({
  head: () => ({ meta: [{ title: "Сброс пароля — Baiyz" }, NOINDEX] }),
  component: Forgot,
});

const t = ru.pub;

function Forgot() {
  const ask = useMutation({ mutationFn: api.forgotPassword });
  return (
    <PublicFrame account>
      <div className="nav-panel nav-public-card">
        <h1>{t.forgotTitle}</h1>
        {ask.isSuccess ? (
          <p role="status">{t.forgotSent}</p>
        ) : (
          <form
            className="nav-form"
            onSubmit={(e) => {
              e.preventDefault();
              ask.mutate(String(new FormData(e.currentTarget).get("email")).trim());
            }}
          >
            <p className="nav-small">{t.forgotText}</p>
            <label className="nav-field">
              {t.email}
              <input name="email" type="email" required autoComplete="email" maxLength={254} />
            </label>
            <FormError error={ask.error} />
            <button type="submit" className="nav-primary" disabled={ask.isPending}>
              {t.forgotSend}
            </button>
          </form>
        )}
        <p className="nav-small">
          <Link to="/login">{t.toLogin}</Link>
        </p>
      </div>
    </PublicFrame>
  );
}
