import { cameFrom } from "@/shared/lib/came-from";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { Loading } from "@/shared/ui/kit";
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
    setMessage(r?.data.detail ?? "Не получилось. Попробуйте ещё раз.");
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
        <h1>Скоро</h1>
        <p>Вход через Telegram пока не включён. Откройте сайт.</p>
      </>,
    );
  if (step === "outside")
    return card(
      <>
        <h1>Откройте из Telegram</h1>
        <p>Эта страница работает внутри Telegram. Откройте Baiyz из меню бота.</p>
        <a className="nav-secondary" href="/login">
          Войти на сайте
        </a>
      </>,
    );
  if (step === "error")
    return card(
      <>
        <h1>Нет связи</h1>
        <p>Проверьте интернет и откройте Baiyz ещё раз.</p>
      </>,
    );

  if (step === "existing" && mail && !byPassword)
    return card(
      <>
        <h1>Войти по почте</h1>
        <p>
          Укажите почту. Мы пришлём код: если на ней есть аккаунт, Telegram подключится к нему, если
          нет, создадим новый.
        </p>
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
              return setMessage(r?.data.detail ?? "Не получилось. Попробуйте ещё раз.");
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
            Почта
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
                Код из письма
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
                <span>Согласен на обработку персональных данных</span>
              </label>
            </>
          )}
          {message && (
            <span className="nav-field-error" role="alert">
              {message}
            </span>
          )}
          <button type="submit" className="nav-primary" disabled={busy || (sent && !consent)}>
            {sent ? "Войти" : "Получить код"}
          </button>
          <button
            type="button"
            className="nav-secondary"
            onClick={() => {
              setMessage("");
              setByPassword(true);
            }}
          >
            Войти по паролю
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
            Назад
          </button>
        </form>
      </>,
    );

  if (step === "existing")
    return card(
      <>
        <h1>Войти в аккаунт</h1>
        <p>Введите почту и пароль от сайта. Этот Telegram будет подключён к аккаунту.</p>
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            void submit("/auth/telegram/link", { email, password });
          }}
        >
          <label className="nav-field">
            Почта
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label className="nav-field">
            Пароль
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
            Войти и подключить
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
              Нет пароля? Войти по коду из письма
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
            Назад
          </button>
        </form>
      </>,
    );

  return card(
    <>
      <h1>{name ? `Привет, ${name}` : "Привет"}</h1>
      <p>Baiyz считает, сколько можно тратить в день, по вашим выпискам.</p>
      <p className="nav-small">
        Аккаунт создастся из вашего Telegram. Почта и пароль не нужны, их можно добавить позже в
        профиле.
      </p>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          void submit("/auth/telegram/register", { consent, name, ...cameFrom() });
        }}
      >
        <label className="nav-checkbox">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          <span>Согласен на обработку персональных данных</span>
        </label>
        <a
          className="nav-consent-more"
          href="/consent"
          onClick={(e) => {
            e.preventDefault();
            webApp()?.openLink(location.origin + "/consent");
          }}
        >
          Подробнее
        </a>
        {message && (
          <span className="nav-field-error" role="alert">
            {message}
          </span>
        )}
        <button type="submit" className="nav-primary" disabled={!consent || busy}>
          Начать
        </button>
        <button
          type="button"
          className="nav-secondary"
          onClick={() => {
            setMessage("");
            setStep("existing");
          }}
        >
          У меня уже есть аккаунт
        </button>
      </form>
    </>,
  );
}
