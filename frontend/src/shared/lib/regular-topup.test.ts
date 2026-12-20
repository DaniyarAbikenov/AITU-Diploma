import { describe, expect, it } from "vitest";
import { batchProposals, needsDecision } from "./regular-topup";

const goal = { accountId: "7", accountName: "Отбасы Депозит *ABCD", name: "Квартира" };
const topup = {
  id: "3",
  name: "Пополнение: Отбасы Депозит *ABCD",
  amount: 22000,
  dayOfMonth: 12,
  estimated: true,
};

describe("regular top-up proposals of an import", () => {
  it("keeps the report open only while something is to decide", () => {
    expect(needsDecision({})).toBe(false);
    expect(needsDecision({ goalProposal: null, topupPayment: null })).toBe(false);
    expect(needsDecision({ goalProposal: goal })).toBe(true);
    expect(needsDecision({ topupPayment: topup })).toBe(true);
  });

  it("takes the proposals of whichever file of a batch brought them", () => {
    expect(batchProposals([{}, { goalProposal: goal }, { topupPayment: topup }])).toEqual({
      goalProposal: goal,
      topupPayment: topup,
    });
    expect(batchProposals([{}, {}])).toEqual({ goalProposal: null, topupPayment: null });
  });
});
