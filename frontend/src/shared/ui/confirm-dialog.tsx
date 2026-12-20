import { useEffect, useState } from "react";
import { ru } from "@/shared/i18n/ru";
import {
  Dialog,
  DialogActions,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";

const t = ru.confirmBox;

type Ask = { text: string; resolve: (yes: boolean) => void };

// One host per page shows the question; `askConfirm` reaches it from any handler, like `window.confirm` did.
let show: ((ask: Ask) => void) | null = null;

/**
 * Asks a yes/no question in the app's own window instead of the browser's `window.confirm`, which looks different
 * in every browser and cannot be styled. Resolves to true on «Да», false on «Отмена», Escape or a click outside.
 * Without a mounted `<ConfirmHost />` (a unit test of one component, a server render) it falls back to the browser's.
 */
export function askConfirm(text: string): Promise<boolean> {
  if (typeof window === "undefined") return Promise.resolve(true);
  if (!show) return Promise.resolve(window.confirm(text));
  const open = show;
  return new Promise((resolve) => open({ text, resolve }));
}

/** Mounted once at the root of the app: the window `askConfirm` opens. */
export function ConfirmHost() {
  const [queue, setQueue] = useState<Ask[]>([]);
  useEffect(() => {
    const mine = (ask: Ask) => setQueue((q) => [...q, ask]);
    show = mine;
    return () => {
      if (show === mine) show = null;
    };
  }, []);
  const current = queue[0];
  const answer = (yes: boolean) => {
    if (!current) return;
    current.resolve(yes);
    setQueue((q) => q.slice(1));
  };
  return (
    <Dialog open={!!current} onOpenChange={(v) => !v && answer(false)}>
      <DialogContent
        className="navigator nav-dialog nav-confirm"
        aria-describedby={undefined}
        onOpenAutoFocus={(e) => {
          // the safe answer gets the focus, so Enter right after a click does not delete anything
          e.preventDefault();
          (e.currentTarget as HTMLElement)
            .querySelector<HTMLButtonElement>("[data-confirm-no]")
            ?.focus();
        }}
      >
        <DialogHeader>
          <DialogTitle>{t.title}</DialogTitle>
        </DialogHeader>
        <p className="nav-confirm-text">{current?.text}</p>
        <DialogActions>
          <button type="button" className="nav-primary" onClick={() => answer(true)}>
            {t.yes}
          </button>
          <button
            type="button"
            className="nav-secondary"
            data-confirm-no=""
            onClick={() => answer(false)}
          >
            {t.no}
          </button>
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
