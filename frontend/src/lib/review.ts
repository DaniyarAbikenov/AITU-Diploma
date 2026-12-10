import type { Transaction } from "@/api/types";
import { ru } from "@/i18n/ru";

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
