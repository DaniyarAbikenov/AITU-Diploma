import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { AssistantAnswer } from "@/shared/api/types";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";

const t = ru.live.assistant;

/** Ready questions as chips. The server counts and words every answer (services/assistant.py); nothing is typed. */
export function AssistantChat() {
  const [open, setOpen] = useState(false);
  const [talk, setTalk] = useState<(AssistantAnswer & { text: string })[]>([]);
  const list = useQuery({ ...q.assistant, enabled: open });
  const ask = useMutation({
    mutationFn: async (x: { id: string; text: string }) => ({
      ...(await api.ask(x.id)),
      text: x.text,
    }),
    onSuccess: (a) => setTalk((before) => [...before, a]),
  });
  const end = useRef<HTMLLIElement>(null);
  useEffect(() => {
    // braces: some browsers return a promise here, and React would call it as a cleanup
    end.current?.scrollIntoView?.({ block: "nearest" });
  }, [talk.length]);
  return (
    <>
      <button type="button" className="nav-secondary" onClick={() => setOpen(true)}>
        {t.open}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{t.open}</DialogTitle>
          </DialogHeader>
          <ol className="nv-chat" aria-live="polite">
            {talk.map((m, i) => (
              <li key={i}>
                <p className="nv-chat-question">{m.text}</p>
                <p className="nv-chat-answer">{m.answer}</p>
                {m.source === "model" && <p className="nav-small">{t.byModel}</p>}
              </li>
            ))}
            {ask.isPending && <li className="nav-small">{ru.common.loading}</li>}
            <li ref={end} aria-hidden />
          </ol>
          {(list.isError || ask.isError) && (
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
                disabled={ask.isPending}
                onClick={() => ask.mutate(x)}
              >
                {x.text}
              </button>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
