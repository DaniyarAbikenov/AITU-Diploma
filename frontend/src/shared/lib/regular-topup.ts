import type { ImportReport } from "@/shared/api/types";

/** The import of a deposit that expects a top-up every month left something for the user to decide: a goal for the
 * deposit or the proposed monthly payment. Then the report stays on screen instead of returning at once. */
export function needsDecision(r: Pick<ImportReport, "goalProposal" | "topupPayment">): boolean {
  return !!r.goalProposal || !!r.topupPayment;
}

/** One report for a batch of files: the proposals of whichever file brought them. */
export function batchProposals(reports: Pick<ImportReport, "goalProposal" | "topupPayment">[]) {
  return {
    goalProposal: reports.find((r) => r.goalProposal)?.goalProposal ?? null,
    topupPayment: reports.find((r) => r.topupPayment)?.topupPayment ?? null,
  };
}
