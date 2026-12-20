import { useEffect, useState } from "react";
import { useRouterState } from "@tanstack/react-router";
import { api } from "@/shared/api/client";
import { CONSENT_VERSION } from "@/shared/i18n/legal";
import { ru } from "@/shared/i18n/ru";
import { gaId, onChoice, readChoice, setChoice, syncAnalytics } from "@/shared/lib/analytics";
import { updateSession, useSession } from "@/shared/lib/auth";
import "@/shared/styles/navigator.css";

const t = ru.analytics;

/**
 * Keeps sending in step with who is signed in and which page is open, and asks the people who accepted the consent
 * before analytics was in it.
 */
export function AnalyticsGate() {
  const session = useSession();
  const path = useRouterState({ select: (s) => s.location.pathname });
  const [, redraw] = useState(0);
  useEffect(() => onChoice(() => redraw((n) => n + 1)), []);
  useEffect(() => {
    syncAnalytics();
  }, [session, path]);
  if (
    !gaId() ||
    !session ||
    session.back ||
    path.startsWith("/admin") ||
    session.user.consentVersion === CONSENT_VERSION ||
    readChoice(session.user.id) !== null
  )
    return null;
  const accept = () => {
    setChoice(session.user.id, "on");
    api
      .giveConsent()
      .then((u) => updateSession({ user: { consentVersion: u.consentVersion } }))
      .catch(() => undefined); // offline: the choice is already kept in the browser
  };
  return (
    <aside className="nav-consent" aria-label={t.title}>
      <p>
        {t.ask}{" "}
        <a href="/privacy" target="_blank" rel="noopener">
          {t.more}
        </a>
      </p>
      <div>
        <button className="nav-consent-yes" onClick={accept}>
          {t.allow}
        </button>
        <button onClick={() => setChoice(session.user.id, "off")}>{t.deny}</button>
      </div>
    </aside>
  );
}
