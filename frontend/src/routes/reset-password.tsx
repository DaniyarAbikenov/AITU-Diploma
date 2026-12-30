import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { PublicFrame } from "@/widgets/shell";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { FormError } from "@/features/forms";
import { NOINDEX } from "@/shared/lib/seo";

export const Route = createFileRoute("/reset-password")({
  head: () => ({ meta: [{ title: "Новый пароль — Baiyz" }, NOINDEX] }),
  component: Reset,
});

const t = ru.pub;

/** The key comes in the address of the link from the letter (?token=...). */
function tokenOfLink(): string {
  return typeof window === "undefined"
    ? ""
    : (new URLSearchParams(window.location.search).get("token") ?? "");
}

function Reset() {
  const token = tokenOfLink();
  const save = useMutation({
    mutationFn: (password: string) => api.resetPassword(token, password),
  });
  return (
    <PublicFrame account>
      <div className="nav-panel nav-public-card">
        <h1>{t.resetTitle}</h1>
        {!token ? (
          <p role="alert">{t.resetNoToken}</p>
        ) : save.isSuccess ? (
          <p role="status">{t.resetDone}</p>
        ) : (
          <form
            className="nav-form"
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate(String(new FormData(e.currentTarget).get("password")));
            }}
          >
            <label className="nav-field">
              {t.password}
              <input
                name="password"
                type="password"
                required
                minLength={10}
                maxLength={128}
                autoComplete="new-password"
              />
            </label>
            <FormError error={save.error} />
            <button type="submit" className="nav-primary" disabled={save.isPending}>
              {t.resetSave}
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
