import { describe, expect, it } from "vitest";
import type { Certificate } from "@/shared/api/types";
import { certificateItems, firstChoices, knownDay, termPayment } from "./certificate";

const loan = {
  id: "1",
  name: "Телефон",
  payment: 25000,
  dayOfMonth: 15,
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
  it("asks for the term of a new loan and refuses one loan twice", () => {
    const choices = firstChoices(cert);
    choices[1] = { ...choices[1], action: "new" };
    expect(certificateItems(cert, choices).problem).toBe("incomplete");
    choices[1] = { ...choices[1], term: "8" };
    const { items, problem } = certificateItems(cert, choices);
    expect(problem).toBeNull();
    expect(items[1]).toMatchObject({ payment: 25000, dayOfMonth: 15 });
    for (const term of ["0", "361", "1.5"]) {
      choices[1] = { ...choices[1], term };
      expect(certificateItems(cert, choices).problem).toBe("incomplete");
    }
    choices[1] = { ...choices[1], action: "1" };
    expect(certificateItems(cert, choices).problem).toBe("twice");
  });
  it("divides the amount borrowed, but the debt left of a card or without a limit", () => {
    const c = { ...contract, limit: 300000 };
    expect(termPayment(c, "12")).toEqual({ sum: 300000, payment: 25000, left: 8, whole: true });
    expect(termPayment({ ...c, limit: null }, "12")).toMatchObject({ payment: 16667, left: 12 });
    expect(termPayment({ ...c, title: "Карта для платежей" }, "4")?.payment).toBe(50000);
    expect(termPayment(c, "")).toBeNull();
  });
  it("takes the day most open loans are paid on", () => {
    const on = (dayOfMonth: number, debtLeft = 1) => ({ ...loan, dayOfMonth, debtLeft });
    expect(knownDay([on(3), on(17), on(17), on(5, 0), on(5, 0), on(5, 0)])).toBe(17);
    expect(knownDay([on(5, 0)])).toBe(5);
    expect(knownDay([])).toBeNull();
  });
});
