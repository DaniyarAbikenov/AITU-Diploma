/**
 * When a new version of the app may take over without asking: a reload must never cost the person what they typed,
 * an open window or a save that is still on its way. The waiting version (lib/pwa.ts) takes over at the first
 * moment that is safe: on the next change of screen, or while the tab or app window is hidden.
 */

/** Saves (POST, PUT, PATCH, DELETE) still on their way: a reload would cut them off. Counted in api/client.ts. */
let writes = 0;
export function beginWrite() {
  writes += 1;
}
export function endWrite() {
  writes = Math.max(0, writes - 1);
}

/** Something was typed or chosen on this screen; forgotten when the person goes to another screen. */
let typed = false;
export function noteTyping() {
  typed = true;
}
export function screenChanged() {
  typed = false;
}

export type Moment = {
  /** A dialog or a bottom sheet is open. */
  dialogOpen: boolean;
  /** The cursor stands in a field. */
  editing: boolean;
  /** Something was typed or chosen on this screen and may not be saved yet. */
  typed: boolean;
  /** A save is on its way. */
  writing: boolean;
};

export const safeMoment = (m: Moment): boolean =>
  !m.dialogOpen && !m.editing && !m.typed && !m.writing;

const DIALOGS = '[role="dialog"], [role="alertdialog"], [aria-modal="true"], dialog[open]';

function editable(el: Element | null): boolean {
  if (!el) return false;
  if (el instanceof HTMLElement && el.isContentEditable) return true;
  const tag = el.tagName;
  if (tag === "TEXTAREA" || tag === "SELECT") return true;
  if (tag !== "INPUT") return false;
  const type = (el as HTMLInputElement).type;
  return ![
    "button",
    "submit",
    "reset",
    "checkbox",
    "radio",
    "range",
    "color",
    "image",
    "hidden",
  ].includes(type);
}

export function readMoment(doc: Document = document): Moment {
  return {
    dialogOpen: doc.querySelector(DIALOGS) !== null,
    editing: editable(doc.activeElement),
    typed,
    writing: writes > 0,
  };
}

/**
 * The screen of an address: the page and its view (`tab`, `section`). Filters, the search line and other parameters
 * change while the person works on the same screen, so they do not count as leaving it.
 */
export function screenKey(href: string): string {
  const url = new URL(href, "http://app.local");
  const p = url.searchParams;
  return [url.pathname, p.get("tab") ?? "", p.get("section") ?? ""].join("|");
}

/** For tests. */
export function _resetSilentUpdateForTest() {
  writes = 0;
  typed = false;
}
