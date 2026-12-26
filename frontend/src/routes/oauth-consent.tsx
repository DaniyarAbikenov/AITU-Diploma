import { useState } from "react";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { PublicFrame } from "@/widgets/shell";
import { ru } from "@/shared/i18n/ru";
import { completeOauth } from "@/shared/lib/auth";

export const Route = createFileRoute("/oauth-consent")({
  head: () => ({
    meta: [
      { title: "Создать аккаунт — Financial Life Navigator" },
      { name: "robots", content: "noindex" },
    ],
  }),
  component: OauthConsent,
});

const t = ru.pub;

/** A new person came back from Google: the provider vouches for the address, the consent is still asked here. */
function OauthConsent() {
  const navigate = useNavigate();
  const ticket =
    typeof window === "undefined"
      ? ""
      : (new URLSearchParams(window.location.search).get("ticket") ?? "");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  return (
    <PublicFrame>
      <div className="nav-panel nav-public-card">
        <h1>{t.oauthConsentTitle}</h1>
        {!ticket ? (
          <p role="alert">{t.oauthConsentNo}</p>
        ) : (
          <form
            className="nav-form"
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              setMessage("");
              try {
                await completeOauth(ticket, consent);
                void navigate({ to: "/onboarding" });
              } catch (err) {
                setMessage((err as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <p>{t.oauthConsentText}</p>
            <label className="nav-checkbox nav-consent">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              <span>Согласен на обработку персональных данных</span>
            </label>
            <a className="nav-consent-more" href="/consent" target="_blank" rel="noreferrer">
              Подробнее
            </a>
            {message && (
              <span className="nav-field-error" role="alert">
                {message}
              </span>
            )}
            <button type="submit" className="nav-primary" disabled={!consent || busy}>
              {t.oauthCreate}
            </button>
          </form>
        )}
      </div>
    </PublicFrame>
  );
}
