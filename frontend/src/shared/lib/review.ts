import type { Transaction } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";

/** Why an operation waits in the review queue, in words; null when it does not wait. */
export function reviewReasonText(
  tx: Pick<Transaction, "needsReview" | "reviewReason" | "reviewCandidates">,
  nameOf: (categoryId: string) => string,
): string | null {
  if (!tx.needsReview) return null;
  const names = (tx.reviewCandidates ?? []).map(nameOf);
  if (tx.reviewReason === "ambiguous" && names.length > 1)
    return ru.tools.reasonAmbiguous(names.join(", "));
  return ru.tools.reasonUnknown;
}

/** The chip of the shared registry's hint, in words; null without a hint. The server decides whether there is one
 * (thresholds, exclusions, the person's own rule): the screen only names it. */
export function hintText(
  tx: Pick<Transaction, "needsReview" | "hint">,
  nameOf: (categoryId: string) => string,
): { label: string; tip: string; name: string } | null {
  if (!tx.needsReview || !tx.hint) return null;
  const name = nameOf(tx.hint.categoryId);
  if (tx.hint.basis === "base")
    return { name, label: ru.tools.hintBase(name), tip: ru.tools.hintBaseTip };
  if (tx.hint.basis === "catalog" || tx.hint.share == null)
    return { name, label: ru.tools.hintCatalog(name), tip: ru.tools.hintCatalogTip };
  return {
    name,
    label: ru.tools.hint(name),
    tip: ru.tools.hintTip(Math.round(tx.hint.share * 100)),
  };
}

export type ReviewGroup<T> = { key: string; name: string; rows: T[] };

/** The queue by the payment's name (the merchant), the most frequent first (equal ones by name); inside a group the
 * order of the queue is kept. */
export function groupByMerchant<T extends Pick<Transaction, "merchant">>(
  rows: T[],
): ReviewGroup<T>[] {
  const groups = new Map<string, ReviewGroup<T>>();
  for (const x of rows) {
    const g = groups.get(x.merchant);
    if (g) g.rows.push(x);
    else groups.set(x.merchant, { key: x.merchant, name: x.merchant, rows: [x] });
  }
  return [...groups.values()].sort(
    (a, b) => b.rows.length - a.rows.length || a.name.localeCompare(b.name, "ru"),
  );
}
