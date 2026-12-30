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

// read on render: the server renders for people with different languages
const schema = () =>
  z.object({
    name: z.string().min(2, ru.pub.nameShort),
    email: z.string().email(ru.pub.emailInvalid),
    password: z.string().min(10, ru.pub.passwordShort(10)).max(128),
    consent: z.boolean().refine((v) => v, ru.pub.consentRequired),
  });
const fields = () =>
  [
    ["name", ru.pub.name, "text", "name"],
    ["email", ru.pub.email, "email", "email"],
    ["password", ru.pub.passwordNew(10), "password", "new-password"],
  ] as const;

function Register() {
  const t = ru.pub;
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema()) });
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
          {fields().map(([f, label, type, auto]) => (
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
            {t.consent}
          </label>
          <p className="nav-small">
            {/* a new tab, so the filled form is not lost */}
            <a href="/consent" target="_blank" rel="noopener">
              {t.consentText}
            </a>
            {" · "}
            <a href="/privacy" target="_blank" rel="noopener">
              {t.privacyLink}
            </a>
          </p>
          {errors.consent && (
            <span className="nav-field-error" role="alert">
              {errors.consent.message as string}
            </span>
          )}
          <button type="submit" className="nav-primary" disabled={isSubmitting}>
            {t.register}
          </button>
          <p className="nav-small">
            {t.haveAccount} <Link to="/login">{t.login}</Link>
          </p>
        </form>
      </div>
    </PublicFrame>
  );
}
