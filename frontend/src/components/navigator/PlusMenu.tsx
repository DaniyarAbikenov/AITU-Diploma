import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { PencilLine, Plus, Upload } from "lucide-react";
import { ru } from "@/i18n/ru";

/** What the «+» can do on this screen; no `statement` means importing is not offered (the demo, someone else's account). */
export type PlusActions = {
  manual: () => void;
  statement?: () => void;
  /** No account yet: the statement is the recommended way in. */
  recommendStatement?: boolean;
};

/** The round «+» in the middle of the phone's bottom bar and its menu of ways to add data. */
export function PlusMenu({
  actions,
  open,
  onOpen,
}: {
  actions: PlusActions;
  open: boolean;
  onOpen: (v: boolean) => void;
}) {
  const button = useRef<HTMLButtonElement | null>(null),
    menu = useRef<HTMLDivElement | null>(null);
  const close = () => {
    onOpen(false);
    button.current?.focus();
  };
  useEffect(() => {
    if (!open) return;
    menu.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();
    // the system «back» moves to another screen: the menu does not stay over it
    const away = () => onOpen(false);
    window.addEventListener("popstate", away);
    return () => window.removeEventListener("popstate", away);
  }, [open, onOpen]);
  const onKey = (e: KeyboardEvent) => {
    if (!open) return;
    if (e.key === "Escape" || e.key === "Tab") {
      e.preventDefault();
      close();
      return;
    }
    const step = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const items = [
      ...(menu.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? []),
    ];
    const at = items.indexOf(document.activeElement as HTMLButtonElement);
    items[(at + step + items.length) % items.length]?.focus();
  };
  const run = (act: () => void) => {
    onOpen(false);
    button.current?.focus();
    act();
  };
  return (
    <div className="nav-plus" onKeyDown={onKey}>
      {open && (
        <>
          <div className="nav-plus-veil" aria-hidden="true" onClick={close} />
          <div
            className="nav-plus-menu"
            id="nav-plus-menu"
            role="menu"
            aria-label={ru.nav.add}
            ref={menu}
          >
            {actions.statement && (
              <button
                type="button"
                role="menuitem"
                className={actions.recommendStatement ? "recommended" : ""}
                onClick={() => run(actions.statement!)}
              >
                <Upload size={20} aria-hidden="true" />
                <span>
                  {ru.nav.addStatement}
                  <small>{ru.nav.addStatementHint}</small>
                </span>
              </button>
            )}
            <button type="button" role="menuitem" onClick={() => run(actions.manual)}>
              <PencilLine size={20} aria-hidden="true" />
              <span>
                {ru.nav.addManual}
                <small>{ru.nav.addManualHint}</small>
              </span>
            </button>
          </div>
        </>
      )}
      <button
        ref={button}
        type="button"
        className="nav-plus-button"
        data-tour="add-operation"
        aria-label={ru.nav.add}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? "nav-plus-menu" : undefined}
        onClick={() => onOpen(!open)}
      >
        <Plus size={28} aria-hidden="true" />
      </button>
    </div>
  );
}
