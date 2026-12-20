import type { ImportUndo } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";

/** What undoing an import removes, in words, from the server's count (services/import_undo.py): the screen counts
 * nothing itself. */
export function undoLines(u: ImportUndo): string[] {
  const t = ru.imports;
  return [
    t.removes(u.operations),
    ...(u.edited ? [t.edited(u.edited)] : []),
    ...(u.linked ? [t.linked(u.linked)] : []),
    ...(u.transfers ? [t.transfers(u.transfers)] : []),
    ...(u.checkpoint ? [t.checkpoint] : []),
    ...(u.removesAccount ? [t.removesAccount] : []),
    ...(u.legacy ? [t.legacy] : []),
    t.keeps,
  ];
}
