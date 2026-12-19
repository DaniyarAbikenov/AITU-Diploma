import { describe, expect, it } from "vitest";
import type { Certificate } from "@/api/types";
import { certificateItems, firstChoices } from "./certificate";

const loan = {
  id: "1",
  name: "Телефон",
  payment: 25000,
  debtLeft: 240000,
  debtTypedOn: "2026-09-01",
};
const contract = {
  key: "a",
  title: "Кредит на Покупки от 14.03.2026",
  debt: 200000,
  overdue: 0,
  closed: false,
  loanId: "1",
};
const cert: Certificate = {
  issuedOn: "2026-10-18",
  loans: [loan],
  contracts: [contract, { ...contract, key: "b", loanId: null }],
};

describe("debt certificate", () => {
  it("preselects the suggested loan and leaves the unknown contract out", () => {
    const choices = firstChoices(cert);
    expect(choices.map((c) => c.action)).toEqual(["1", "skip"]);
    expect(certificateItems(cert, choices).items).toEqual([
      { key: "a", action: "update", loanId: "1", debt: 200000, overdue: 0, closedOn: null },
    ]);
  });
  it("does not preselect over a newer debt", () => {
    const newer = { ...cert, loans: [{ ...loan, debtTypedOn: "2026-10-19" }] };
    expect(firstChoices(newer)[0].action).toBe("skip");
  });
  it("asks for the payment of a new loan and refuses one loan twice", () => {
    const choices = firstChoices(cert);
    choices[1] = { ...choices[1], action: "new" };
    expect(certificateItems(cert, choices).problem).toBe("incomplete");
    choices[1] = { ...choices[1], payment: "8000", day: "2" };
    expect(certificateItems(cert, choices).problem).toBeNull();
    choices[1] = { ...choices[1], action: "1" };
    expect(certificateItems(cert, choices).problem).toBe("twice");
  });
});
