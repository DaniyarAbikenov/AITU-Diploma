import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { PublicFrame } from "@/widgets/shell";
import { GoogleIcon } from "@/shared/ui/GoogleIcon";
import { ru } from "@/shared/i18n/ru";
import { previewMeta } from "@/shared/lib/link-preview";
import { useQuery } from "@tanstack/react-query";
import { Fingerprint } from "lucide-react";
import { q } from "@/shared/api/client";
import { getRole, signIn, signInWithPasskey } from "@/shared/lib/auth";
import { cancelled, passkeysSupported } from "@/shared/lib/passkeys";
import { API_BASE, demoEnabled } from "@/shared/lib/env";
import { NOINDEX } from "@/shared/lib/seo";

export const Route = createFileRoute("/login")({
  head: () => ({
    meta: [
      ...previewMeta({
        title: ru.titles.login,
        description: ru.titles.loginText,
        path: "/login",
      }),
      NOINDEX,
    ],
  }),
  component: Login,
});

const t = ru.pub;
const loginSchema = z.object({
  email: z.string().email(t.emailInvalid),
  password: z.string().min(6, t.passwordShort(6)),
});

/** ?next=/... returns the user to the page that asked for sign-in (local paths only); default is Navigator. */
function safeNext(): "/navigator" | "/onboarding" {
  const next =
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("next");
  return next === "/onboarding" ? "/onboarding" : "/navigator";
}

/** The sign-in an outside AI client sent the person to: back to its consent window, same site only. */
function oauthNext(): string | null {
  const next =
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("next");
  return next && /^\/oauth\/mcp\?[^\s]*$/.test(next) ? next : null;
}

function Login() {
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" } });
  const site = useQuery(q.siteState).data;
  const passkeys = site?.passkeys && passkeysSupported();
  const oauthError =
    typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("oauth");
  const withPasskey = async () => {
    try {
      await signInWithPasskey();
      const back = oauthNext();
      if (back) window.location.assign(back);
      else navigate({ to: getRole() === "observer" ? "/observer" : safeNext() });
    } catch (e) {
      if (!cancelled(e)) setError("password", { message: (e as Error).message });
    }
  };
  return (
    <PublicFrame account>
      <div className="nav-panel nav-public-card">
        <h1>{t.loginTitle}</h1>
        {oauthError && (
          <p className="nav-field-error" role="alert">
            {t.oauthErrors[oauthError] ?? t.oauthErrors.failed}
          </p>
        )}
        {site?.oauth?.includes("google") && (
          <a className="nav-secondary nav-oauth" href={`${API_BASE}/auth/oauth/google/start`}>
            <GoogleIcon /> {t.googleLogin}
          </a>
        )}
        {passkeys && (
          <>
            <button type="button" className="nav-primary" onClick={withPasskey}>
              <Fingerprint size={18} aria-hidden="true" /> {t.passkeyLogin}
            </button>
            <p className="nav-small">{t.passkeyOr}</p>
          </>
        )}
        <form
          className="nav-form"
          onSubmit={handleSubmit(async (v) => {
            try {
              await signIn(v.email, v.password);
              const back = oauthNext();
              if (back) window.location.assign(back);
              else navigate({ to: getRole() === "observer" ? "/observer" : safeNext() });
            } catch (e) {
              setError("password", { message: (e as Error).message });
            }
          })}
        >
          <label className="nav-field">
            {t.email}
            <input
              type="email"
              autoComplete="email"
              aria-invalid={!!errors.email}
              {...register("email")}
            />
            {errors.email && <span className="nav-field-error">{errors.email.message}</span>}
          </label>
          <label className="nav-field">
            {t.password}
            <input
              type="password"
              autoComplete="current-password"
              aria-invalid={!!errors.password}
              {...register("password")}
            />
            {errors.password && (
              <span className="nav-field-error" role="alert">
                {errors.password.message}
              </span>
            )}
          </label>
          <button type="submit" className="nav-primary" disabled={isSubmitting}>
            {t.login}
          </button>
          {site?.mail && (
            <p className="nav-small">
              <Link to="/forgot-password">{t.forgotLink}</Link>
            </p>
          )}
          <p className="nav-small">
            {t.noAccount} <Link to="/register">{t.register}</Link>
            {demoEnabled() && (
              <>
                {" "}
                · <a href="/navigator?mode=demo">{t.demo}</a>
              </>
            )}
          </p>
        </form>
      </div>
    </PublicFrame>
  );
}
