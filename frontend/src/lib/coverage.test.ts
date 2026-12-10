import { describe, expect, it } from "vitest";
import type { AccountCoverage, Coverage } from "@/api/types";
import { coverageNotes } from "./coverage";

const day = (iso: string) => iso;
const acc = (p: Partial<AccountCoverage> = {}): AccountCoverage => ({
  accountId: "1",
  bank: "Kaspi Bank",
  name: "Gold",
  coveredFrom: "2026-06-01",
  coveredTo: "2026-10-15",
  coveredDays: 120,
  daysSinceLast: 5,
  gaps: [],
  quiet: [],
  ...p,
});
const cov = (accounts: AccountCoverage[], enough = true): Coverage => ({
  accounts,
  historyDays: enough ? 120 : 40,
  needDays: 90,
  enough,
});

describe("coverageNotes", () => {
  it("names each gap with its dates and length, warnings before the whole accounts", () => {
    const notes = coverageNotes(
      cov([
        acc({ accountId: "2", name: "Депозит" }),
        acc({ gaps: [{ start: "2026-07-01", end: "2026-08-31", days: 62 }] }),
      ]),
      day,
    );
    expect(notes.map((n) => n.warn)).toEqual([true, false]);
    expect(notes[0].text).toContain("с 2026-07-01 по 2026-08-31 (62 дн.)");
    expect(notes[1].text).toContain("Депозит: выписки без пропусков");
  });

  it("says when the history is too short for the probabilities", () => {
    const notes = coverageNotes(cov([acc()], false), day);
    expect(notes[0]).toMatchObject({ accountId: null, warn: true });
    expect(notes[0].text).toContain("40 дн.");
  });

  it("is empty without statements", () => {
    expect(coverageNotes(cov([], false), day)).toEqual([]);
  });
});
