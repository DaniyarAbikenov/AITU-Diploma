import type { ImportPreview, ImportReport } from "@/shared/api/types";
import type { LocalStatement } from "@/shared/lib/local-parse";

/** Two requests per file (preview and import) against the server limit of 40 parses per person in 15 minutes. */
export const MAX_FILES = 15;

export interface ImportItem {
  key: string;
  file: File;
  state: "queued" | "reading" | "ready" | "failed" | "importing" | "done";
  preview?: ImportPreview;
  /** "new" or the id of the user's account the statement goes to. */
  target: string;
  error?: string;
  /** Read on the device: the operations that are sent instead of the file. */
  local?: LocalStatement;
  /** The device could not read it: the server may be asked, with the person's yes. */
  canServer?: boolean;
  /** The person agreed to send the file: it is read on the server this time. */
  viaServer?: boolean;
  report?: ImportReport;
  /** A debt certificate that was confirmed: how many loans it updated and added. */
  saved?: { updated: number; created: number; closed?: number };
}

/** What the server is told for one file of a batch. "New account" for a statement the server could not match is sent
 * as "auto": the first file of an account creates it, and the next statements of the same account in this batch
 * (another month) find it by the number instead of creating a second copy. A user who chose "new" although an account
 * was suggested gets a new one. */
export function batchTarget(
  target: string,
  preview: Pick<ImportPreview, "suggestedAccountId">,
): string {
  return target === "new" && !preview.suggestedAccountId ? "auto" : target;
}

const accountKey = (p: ImportPreview) =>
  `${p.bank}|${p.numberMask ?? `name:${p.accountName}`}|${p.currency}`;

/** True when another file of the batch is a statement of the same not yet existing account: both go to one new account. */
export function sameNewAccount(item: ImportItem, items: ImportItem[]): boolean {
  const p = item.preview;
  if (!p || batchTarget(item.target, p) !== "auto") return false;
  return items.some(
    (o) =>
      o.key !== item.key &&
      o.preview &&
      batchTarget(o.target, o.preview) === "auto" &&
      accountKey(o.preview) === accountKey(p),
  );
}
