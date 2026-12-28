import { describe, expect, it } from "vitest";
import { toBody, type LocalStatement } from "./local-parse";

const st: LocalStatement = {
  bank: "Halyk",
  accountName: "Halyk *1234",
  accountMask: "*1234",
  currency: "KZT",
  warnings: [],
  notes: [],
  regularTopup: false,
  rows: [
    {
      bookedOn: "2026-12-02",
      amountMinor: -500000,
      merchant: "Перевод: Иванов Иван",
      masked: "Перевод: И. И.",
      currency: "KZT",
      internal: false,
      ref: null,
      category: "transfers",
      deal: null,
    },
  ],
};

describe("what is sent for a statement read on the device", () => {
  it("is the hidden text by default and carries no extra field", () => {
    const body = toBody(st, true);
    expect(body.rows[0].merchant).toBe("Перевод: И. И.");
    expect(JSON.stringify(body)).not.toContain("Иванов");
    expect(Object.keys(body.rows[0])).not.toContain("masked");
  });
  it("is the full text only when the person turned the hiding off", () => {
    expect(toBody(st, false).rows[0].merchant).toBe("Перевод: Иванов Иван");
  });
  it("names the account only when asked", () => {
    expect(toBody(st, true).accountId).toBeUndefined();
    expect(toBody(st, true, "auto").accountId).toBe("auto");
  });
});
