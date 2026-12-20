import { describe, expect, it } from "vitest";
import type { ImportPreview } from "@/shared/api/types";
import { batchTarget, sameNewAccount, type ImportItem } from "./import-batch";

const preview = (p: Partial<ImportPreview> = {}): ImportPreview => ({
  bank: "ForteBank",
  accountName: "Forte Депозит *1234",
  numberMask: "*1234",
  currency: "KZT",
  operations: 3,
  suggestedAccountId: null,
  matchedBy: null,
  needsChoice: true,
  accounts: [],
  ...p,
});
const item = (key: string, p: ImportPreview, target = "new"): ImportItem => ({
  key,
  file: new File([], `${key}.pdf`),
  state: "ready",
  preview: p,
  target,
});

describe("batchTarget", () => {
  it("lets the server create an unmatched account once for the whole batch", () => {
    expect(batchTarget("new", { suggestedAccountId: null })).toBe("auto");
  });
  it("keeps the user's choice of a new account over a suggested one, and a chosen account", () => {
    expect(batchTarget("new", { suggestedAccountId: "7" })).toBe("new");
    expect(batchTarget("7", { suggestedAccountId: null })).toBe("7");
  });
});

describe("sameNewAccount", () => {
  it("finds two statements of one new account", () => {
    const items = [
      item("a", preview()),
      item("b", preview({ periodFrom: "2026-11-01" })),
      item("c", preview({ numberMask: "*9999" })),
    ];
    expect(sameNewAccount(items[0], items)).toBe(true);
    expect(sameNewAccount(items[2], items)).toBe(false);
  });
  it("ignores statements going to an existing account", () => {
    const items = [item("a", preview()), item("b", preview(), "5")];
    expect(sameNewAccount(items[0], items)).toBe(false);
  });
});
