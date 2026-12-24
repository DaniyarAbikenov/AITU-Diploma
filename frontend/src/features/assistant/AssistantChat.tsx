import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { ChatTurn } from "@/shared/api/types";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";

const t = ru.live.assistant;

type Line = {
  key: string;
  role: "user" | "assistant";
  text: string;
  byModel: boolean;
  sources: string[];
};

const fromTurn = (x: ChatTurn): Line => ({
  key: `h${x.id}`,
  role: x.role,
  text: x.text,
  byModel: x.source === "model",
  sources: x.sources,
});

/**
 * The assistant: ready questions as chips (the server counts and words every answer, services/assistant.py) and, when a
 * model is connected, a free question with a history kept on the server (services/assistant_agent.py). Every number of
 * an answer was checked against the figures of the app; the page names the sources of general knowledge.
 */
export function AssistantChat() {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [chips, setChips] = useState<Line[]>([]);
  const client = useQueryClient();
  const list = useQuery({ ...q.assistant, enabled: open });
  const history = useQuery({ ...q.chatHistory, enabled: open && list.data?.model === true });
  const ask = useMutation({
    mutationFn: async (x: { id: string; text: string }) => ({
      ...(await api.ask(x.id)),
      text: x.text,
    }),
    onSuccess: (a) =>
      setChips((before) => [
        ...before,
        { key: `c${before.length}q`, role: "user", text: a.text, byModel: false, sources: [] },
        {
          key: `c${before.length}a`,
          role: "assistant",
          text: a.answer,
          byModel: a.source === "model",
          sources: [],
        },
      ]),
  });
  const chat = useMutation({
    mutationFn: (value: string) => api.chat(value),
    onSuccess: () => client.invalidateQueries({ queryKey: q.chatHistory.queryKey }),
  });
  const clear = useMutation({
    mutationFn: () => api.clearChat(),
    onSuccess: () => {
      setChips([]);
      return client.invalidateQueries({ queryKey: q.chatHistory.queryKey });
    },
  });
  const lines = [...(history.data?.items.map(fromTurn) ?? []), ...chips];
  const end = useRef<HTMLLIElement>(null);
  useEffect(() => {
    // braces: some browsers return a promise here, and React would call it as a cleanup
    end.current?.scrollIntoView?.({ block: "nearest" });
  }, [lines.length]);
  const busy = ask.isPending || chat.isPending;
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    const value = text.trim();
    if (!value || busy) return;
    setText("");
    chat.mutate(value);
  };
  return (
    <>
      <button type="button" className="nav-secondary" onClick={() => setOpen(true)}>
        {t.open}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent aria-describedby={undefined}>
          <DialogHeader>
            <div className="nv-chat-head">
              <DialogTitle>{t.title}</DialogTitle>
              {lines.length > 0 && (
                <button
                  type="button"
                  className="nv-chip"
                  disabled={clear.isPending}
                  onClick={() => clear.mutate()}
                >
                  {t.clear}
                </button>
              )}
            </div>
          </DialogHeader>
          <p className="nav-small">{t.notice}</p>
          <ol className="nv-chat" aria-live="polite">
            {lines.map((m) => (
              <li key={m.key}>
                <p className={m.role === "user" ? "nv-chat-question" : "nv-chat-answer"}>
                  {m.text}
                </p>
                {m.role === "assistant" && m.byModel && <p className="nav-small">{t.byModel}</p>}
                {m.sources.length > 0 && (
                  <p className="nav-small">{t.source(m.sources.join(", "))}</p>
                )}
              </li>
            ))}
            {busy && <li className="nav-small">{ru.common.loading}</li>}
            <li ref={end} aria-hidden />
          </ol>
          {(list.isError || ask.isError || chat.isError) && (
            <p className="nav-error" role="alert">
              {ru.common.loadError}
            </p>
          )}
          <div className="nv-chips">
            {list.data?.questions.map((x) => (
              <button
                key={x.id}
                type="button"
                className="nv-chip"
                disabled={busy}
                onClick={() => ask.mutate(x)}
              >
                {x.text}
              </button>
            ))}
          </div>
          {list.data?.model && (
            <form className="nv-chat-form" onSubmit={send}>
              <input
                value={text}
                maxLength={300}
                placeholder={t.placeholder}
                aria-label={t.placeholder}
                onChange={(e) => setText(e.target.value)}
              />
              <button type="submit" className="nav-primary" disabled={busy || !text.trim()}>
                {t.send}
              </button>
            </form>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
