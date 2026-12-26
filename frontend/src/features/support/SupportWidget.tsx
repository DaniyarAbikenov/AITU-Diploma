import { useCallback, useEffect, useRef, useState } from "react";
import { useRouterState } from "@tanstack/react-router";
import { supportApi, type SupportSay, type SupportState } from "@/shared/api/support";
import "./support.css";

const KEY = "support_token";
const t = {
  open: "Написать в поддержку",
  title: "Поддержка",
  close: "Закрыть",
  placeholder: "Ваше сообщение",
  email: "name@example.com",
  send: "Отправить",
  more: "Добавить ещё",
  helped: "Помогло",
  notHelped: "Не помогло, продолжу писать",
  done: "Это всё",
  failed: "Сообщение не отправилось. Попробуйте ещё раз.",
};

const stored = () => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
};
const keep = (token: string | null) => {
  try {
    if (token) localStorage.setItem(KEY, token);
    else localStorage.removeItem(KEY);
  } catch {
    /* private mode: the conversation lasts until the page is closed */
  }
};

/** The chat in the lower right corner: the person describes what happened, the bot offers ready answers as buttons,
    and when the person says that is all it asks for an e-mail so that staff can answer (services/support.py). */
export function SupportWidget() {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<SupportState | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const feed = useRef<HTMLDivElement>(null);
  const page = useRouterState({ select: (s) => s.location.pathname });

  const say = useCallback(
    async (b: SupportSay) => {
      setBusy(true);
      setError(false);
      try {
        const next = await supportApi.say({ ...b, token: state?.token ?? stored(), page });
        keep(next.token);
        setState(next);
        setText(next.askEmail && next.emailGuess && !b.text ? next.emailGuess : "");
      } catch {
        setError(true);
      } finally {
        setBusy(false);
      }
    },
    [state?.token, page],
  );

  // opening: the old conversation if the browser has one, otherwise a new one with the greeting
  useEffect(() => {
    if (!open || state) return;
    const token = stored();
    (async () => {
      if (token) {
        try {
          setState(await supportApi.thread(token));
          return;
        } catch {
          keep(null);
        }
      }
      await say({});
    })();
  }, [open, state, say]);

  useEffect(() => {
    if (feed.current) feed.current.scrollTop = feed.current.scrollHeight;
  }, [state?.messages.length, open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const value = text.trim();
    if (!value || busy) return;
    void say({ text: value });
  };

  const last = state?.messages.at(-1);
  const chips: { title: string; send: SupportSay }[] = [];
  if (state) {
    for (const s of state.suggestions)
      chips.push({
        title: s.title,
        send: s.key === "other" ? { action: "other" } : { faq: s.key },
      });
    if (state.followUp && last?.role === "bot")
      chips.push(
        { title: t.helped, send: { action: "helped" } },
        { title: t.notHelped, send: { action: "not_helped" } },
      );
    if ((state.canFinish || state.followUp) && !state.askEmail)
      chips.push({ title: t.done, send: { action: "done" } });
  }

  return (
    <div className="sup-root">
      {open && (
        <section className="sup-panel" role="dialog" aria-label={t.title}>
          <header className="sup-head">
            <h2>{t.title}</h2>
            <button type="button" className="sup-close" onClick={() => setOpen(false)}>
              {t.close}
            </button>
          </header>
          <div className="sup-feed" ref={feed} aria-live="polite">
            {state?.messages.map((m) => (
              <p key={m.id} className={`sup-msg sup-${m.role}`}>
                {m.text}
              </p>
            ))}
            {error && <p className="sup-msg sup-bot sup-error">{t.failed}</p>}
          </div>
          {chips.length > 0 && (
            <div className="sup-chips">
              {chips.map((c) => (
                <button
                  key={c.title}
                  type="button"
                  disabled={busy}
                  onClick={() => void say(c.send)}
                >
                  {c.title}
                </button>
              ))}
            </div>
          )}
          <form className="sup-form" onSubmit={submit}>
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={state?.askEmail ? 254 : 1000}
              type={state?.askEmail ? "email" : "text"}
              inputMode={state?.askEmail ? "email" : "text"}
              autoComplete={state?.askEmail ? "email" : "off"}
              placeholder={state?.askEmail ? t.email : state?.sent ? t.more : t.placeholder}
              aria-label={t.placeholder}
              enterKeyHint="send"
            />
            <button type="submit" disabled={busy || !text.trim()}>
              {t.send}
            </button>
          </form>
        </section>
      )}
      <button
        type="button"
        className="sup-fab"
        aria-label={t.open}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <svg
          viewBox="0 0 24 24"
          width="24"
          height="24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          {open ? (
            <path d="M6 6l12 12M18 6L6 18" />
          ) : (
            <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />
          )}
        </svg>
      </button>
    </div>
  );
}
