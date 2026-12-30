import { cameFrom } from "@/shared/lib/came-from";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Loading } from "@/shared/ui/kit";
import { ru } from "@/shared/i18n/ru";
import { PublicFrame } from "@/widgets/shell";
import { API_BASE } from "@/shared/lib/env";
import { adoptSession } from "@/shared/lib/auth";
import type { User } from "@/shared/api/types";
import { haptic, installBearer, loadTelegram, prepareWebApp, webApp } from "@/shared/lib/telegram";

export const Route = createFileRoute("/tg")({
  head: () => ({ meta: [{ title: "Baiyz" }, { name: "robots", content: "noindex" }] }),
  component: TelegramStart,
});

type AuthAnswer = { token?: string | null; csrf: string; user: User; onboarded: boolean };
type Step = "loading" | "outside" | "closed" | "welcome" | "existing" | "error";

async function post<T>(
  path: string,
  body: unknown,
): Promise<{ ok: boolean; status: number; data: T }> {
  const res = await fetch(API_BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return { ok: res.ok, status: res.status, data: (await res.json().catch(() => ({}))) as T };
}

/** The Mini App: the same site, opened from the bot. The sign-in is the data Telegram signs, checked by the server. */
function TelegramStart() {
  const t = ru.tg;
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>("loading");
  const [name, setName] = useState("");
  const [consent, setConsent] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [mail, setMail] = useState(false);
  const [byPassword, setByPassword] = useState(true); // the password is the quick way in; the code is for those without one
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const initData = () => webApp()?.initData ?? "";

  const enter = (a: AuthAnswer) => {
    if (a.token) installBearer(a.token);
    adoptSession(a);
    haptic("success");
    void navigate({ to: a.onboarded ? "/navigator" : "/onboarding" });
  };

  useEffect(() => {
    let alive = true;
    void (async () => {
      const app = await loadTelegram();
      if (!alive) return;
      if (!app?.initData) return setStep("outside");
      prepareWebApp(app);
      const r = await post<{ status?: "signed_in" | "new"; firstName?: string; auth?: AuthAnswer }>(
        "/auth/telegram",
        { initData: app.initData },
      ).catch(() => null);
      if (!alive) return;
      if (!r) return setStep("error");
      void fetch(API_BASE + "/features/public")
        .then((x) => x.json())
        .then((x: { mail?: boolean }) => alive && setMail(!!x.mail))
        .catch(() => undefined);
      if (r.status === 404) return setStep("closed");
      if (!r.ok) return setStep("outside");
      if (r.data.status === "signed_in" && r.data.auth) return enter(r.data.auth);
      setName(r.data.firstName ?? "");
      setStep("welcome");
    })();
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function submit(path: string, body: Record<string, unknown>) {
    setBusy(true);
    setMessage("");
    const r = await post<AuthAnswer & { detail?: string }>(path, {
      initData: initData(),
      ...body,
    }).catch(() => null);
    setBusy(false);
    if (r?.ok) return enter(r.data);
    haptic("error");
    setMessage(r?.data.detail ?? t.failed);
  }

  const card = (children: React.ReactNode) => (
    <PublicFrame>
      <div className="nav-panel nav-public-card">{children}</div>
    </PublicFrame>
  );

  if (step === "loading") return card(<Loading rows={3} h={48} />);
  if (step === "closed")
    return card(
      <>
        <h1>{t.soon}</h1>
        <p>{t.closed}</p>
      </>,
    );
  if (step === "outside")
    return card(
      <>
        <h1>{t.outsideTitle}</h1>
        <p>{t.outside}</p>
        <a className="nav-secondary" href="/login">
          {t.onSite}
        </a>
      </>,
    );
  if (step === "error")
    return card(
      <>
        <h1>{t.offlineTitle}</h1>
        <p>{t.offline}</p>
      </>,
    );

  if (step === "existing" && mail && !byPassword)
    return card(
      <>
        <h1>{t.byMailTitle}</h1>
        <p>{t.byMail}</p>
        <form
          className="nav-form"
          onSubmit={async (e) => {
            e.preventDefault();
            if (!sent) {
              setBusy(true);
              setMessage("");
              const r = await post<{ detail?: string }>("/auth/telegram/email", {
                initData: initData(),
                email,
              }).catch(() => null);
              setBusy(false);
              if (r?.ok) return setSent(true);
              haptic("error");
              return setMessage(r?.data.detail ?? t.failed);
            }
            void submit("/auth/telegram/email/verify", {
              email,
              code,
              consent,
              name,
              ...cameFrom(),
            });
          }}
        >
          <label className="nav-field">
            {t.mail}
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              readOnly={sent}
              required
            />
          </label>
          {sent && (
            <>
              <label className="nav-field">
                {t.code}
                <input
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                  required
                />
              </label>
              <label className="nav-checkbox">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => setConsent(e.target.checked)}
                />
                <span>{t.consent}</span>
              </label>
            </>
          )}
          {message && (
            <span className="nav-field-error" role="alert">
              {message}
            </span>
          )}
          <button type="submit" className="nav-primary" disabled={busy || (sent && !consent)}>
            {sent ? t.enter : t.getCode}
          </button>
          <button
            type="button"
            className="nav-secondary"
            onClick={() => {
              setMessage("");
              setByPassword(true);
            }}
          >
            {t.usePassword}
          </button>
          <button
            type="button"
            className="nav-secondary"
            onClick={() => {
              setMessage("");
              setSent(false);
              setCode("");
              setStep("welcome");
            }}
          >
            {t.back}
          </button>
        </form>
      </>,
    );

  if (step === "existing")
    return card(
      <>
        <h1>{t.accountTitle}</h1>
        <p>{t.account}</p>
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            void submit("/auth/telegram/link", { email, password });
          }}
        >
          <label className="nav-field">
            {t.mail}
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label className="nav-field">
            {t.password}
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          {message && (
            <span className="nav-field-error" role="alert">
              {message}
            </span>
          )}
          <button type="submit" className="nav-primary" disabled={busy}>
            {t.enterAndLink}
          </button>
          {mail && (
            <button
              type="button"
              className="nav-secondary"
              onClick={() => {
                setMessage("");
                setByPassword(false);
              }}
            >
              {t.noPassword}
            </button>
          )}
          <button
            type="button"
            className="nav-secondary"
            onClick={() => {
              setMessage("");
              setStep("welcome");
            }}
          >
            {t.back}
          </button>
        </form>
      </>,
    );

  return card(
    <>
      <h1>{t.hello(name)}</h1>
      <p>{t.about}</p>
      <p className="nav-small">{t.aboutAccount}</p>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          void submit("/auth/telegram/register", { consent, name, ...cameFrom() });
        }}
      >
        <label className="nav-checkbox">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>{t.consent}</span>
        </label>
        <a
          className="nav-consent-more"
          href="/consent"
          onClick={(e) => {
            e.preventDefault();
            webApp()?.openLink(location.origin + "/consent");
          }}
        >
          {t.more}
        </a>
        {message && (
          <span className="nav-field-error" role="alert">
            {message}
          </span>
        )}
        <button type="submit" className="nav-primary" disabled={!consent || busy}>
          {t.start}
        </button>
        <button
          type="button"
          className="nav-secondary"
          onClick={() => {
            setMessage("");
            setStep("existing");
          }}
        >
          {t.haveAccount}
        </button>
      </form>
    </>,
  );
}
