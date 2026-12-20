import { describe, expect, it } from "vitest";
import type { AccountCoverage, Coverage } from "@/shared/api/types";
import { coverageNotes, coverageRows } from "./coverage";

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

describe("coverageRows", () => {
  it("cuts an account into covered days, a hole, a quiet stretch and the days after the last statement", () => {
    const [row] = coverageRows(
      cov([
        acc({
          gaps: [{ start: "2026-07-01", end: "2026-07-10", days: 10 }],
          quiet: [{ start: "2026-08-01", end: "2026-08-31", days: 31 }],
        }),
      ]),
      "2026-10-20",
    );
    expect(row.name).toBe("Kaspi Bank · Gold");
    expect(row.segments.map((s) => [s.kind, s.start, s.end])).toEqual([
      ["covered", "2026-06-01", "2026-06-30"],
      ["gap", "2026-07-01", "2026-07-10"],
      ["covered", "2026-07-11", "2026-07-31"],
      ["quiet", "2026-08-01", "2026-08-31"],
      ["covered", "2026-09-01", "2026-10-15"],
      ["after", "2026-10-16", "2026-10-20"],
    ]);
    expect(row.segments[1].days).toBe(10);
  });

  it("a whole account up to yesterday is one covered span with nothing after it", () => {
    const [row] = coverageRows(cov([acc({ coveredTo: "2026-10-19" })]), "2026-10-20");
    expect(row.segments).toEqual([
      { start: "2026-06-01", end: "2026-10-19", days: 141, kind: "covered" },
    ]);
  });

  it("overlapping spans from the server do not produce negative or repeated days", () => {
    const [row] = coverageRows(
      cov([
        acc({
          gaps: [{ start: "2026-07-01", end: "2026-07-10", days: 10 }],
          quiet: [{ start: "2026-07-05", end: "2026-07-20", days: 16 }],
        }),
      ]),
      "2026-10-16",
    );
    const days = row.segments.reduce((n, s) => n + s.days, 0);
    expect(days).toBe(137); // 1 June … 15 October, the next day is not "after"
    expect(row.segments.every((s) => s.days > 0)).toBe(true);
  });
});
