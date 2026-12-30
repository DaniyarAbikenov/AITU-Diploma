import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import { PublicFrame } from "@/widgets/shell";
import { ru } from "@/shared/i18n/ru";
import { previewMeta } from "@/shared/lib/link-preview";
import { track } from "@/shared/lib/analytics";
import { register as registerUser } from "@/shared/lib/auth";
import { rolesRu } from "@/shared/i18n/ru-admin";
import { NOINDEX } from "@/shared/lib/seo";

export const Route = createFileRoute("/register")({
  head: () => ({
    meta: [
      ...previewMeta({
        title: ru.titles.register,
        description: ru.titles.registerText,
        path: "/register",
      }),
      NOINDEX,
    ],
  }),
  component: Register,
});

const t = ru.pub;
const schema = z.object({
  name: z.string().min(2, t.nameShort),
  email: z.string().email(t.emailInvalid),
  password: z.string().min(10, t.passwordShort(10)).max(128),
  consent: z.boolean().refine((v) => v, rolesRu.consentRequired),
});
const FIELDS = [
  ["name", t.name, "text", "name"],
  ["email", t.email, "email", "email"],
  ["password", t.password, "password", "new-password"],
] as const;

function Register() {
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema) });
  const closed = useQuery(q.siteState).data?.registration;
  if (closed)
    return (
      <PublicFrame account>
        <div className="nav-panel nav-public-card">
          <h1>{ru.site.registrationClosed}</h1>
          <p>{closed}</p>
          <p className="nav-small">
            {t.haveAccount} <Link to="/login">{t.login}</Link>
          </p>
        </div>
      </PublicFrame>
    );
  return (
    <PublicFrame account>
      <div className="nav-panel nav-public-card">
        <h1>{t.registerTitle}</h1>
        <form
          className="nav-form"
          onSubmit={handleSubmit(async (v) => {
            try {
              await registerUser(v.email, v.name, v.password, { consent: v.consent });
              track("sign_up");
              navigate({ to: "/onboarding" });
            } catch (e) {
              setError("email", { message: (e as Error).message });
            }
          })}
        >
          {FIELDS.map(([f, label, type, auto]) => (
            <label key={f} className="nav-field">
              {label}
              <input type={type} autoComplete={auto} aria-invalid={!!errors[f]} {...register(f)} />
              {errors[f] && (
                <span className="nav-field-error" role="alert">
                  {errors[f]?.message as string}
                </span>
              )}
            </label>
          ))}
          <label className="nav-checkbox">
            <input type="checkbox" aria-invalid={!!errors.consent} {...register("consent")} />{" "}
            {rolesRu.consent}
          </label>
          <p className="nav-small">
            {/* a new tab, so the filled form is not lost */}
            <a href="/consent" target="_blank" rel="noopener">
              {rolesRu.consentText}
            </a>
            {" · "}
            <a href="/privacy" target="_blank" rel="noopener">
              {rolesRu.privacyLink}
            </a>
          </p>
          {errors.consent && (
            <span className="nav-field-error" role="alert">
              {errors.consent.message as string}
            </span>
          )}
          <button type="submit" className="nav-primary" disabled={isSubmitting}>
            {t.continue}
          </button>
          <p className="nav-small">
            {t.haveAccount} <Link to="/login">{t.login}</Link>
          </p>
        </form>
      </div>
    </PublicFrame>
  );
}
