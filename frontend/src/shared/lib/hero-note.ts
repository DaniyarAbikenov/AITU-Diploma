/** The notes under the limit that only say what was already counted («Минус на счёте учтён»). The user can hide one: the
 *  figure stays as it was and the account stays on the accounts page; only the note goes. It is kept in this browser; when the
 *  note is no longer true (the minus is closed) the mark is cleared, so a new minus is shown once again. */
export const HIDEABLE_NOTES = ["on_credit"] as const;
const key = (tag: string) => `hero-note-hidden:${tag}`;

export function noteHidden(tag: string | null | undefined): boolean {
  if (!tag) return false;
  try {
    return localStorage.getItem(key(tag)) === "1";
  } catch {
    return false;
  }
}

export function hideNote(tag: string) {
  try {
    localStorage.setItem(key(tag), "1");
  } catch {
    // private mode: the note comes back on the next visit
  }
}

export function forgetNotes(current: string | null | undefined) {
  try {
    for (const tag of HIDEABLE_NOTES) if (tag !== current) localStorage.removeItem(key(tag));
  } catch {
    // nothing to clear
  }
}
