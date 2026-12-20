import { describe, expect, it } from "vitest";
import {
  caretAfterDigits,
  dayPresets,
  maskDigits,
  monthPresets,
  monthWeeks,
  parseDay,
  parseMonth,
  shiftDay,
  shiftMonthIso,
  showDay,
  showMonth,
} from "./date-input";

describe("parseDay", () => {
  it("reads the usual ways to type a date", () => {
    for (const s of [
      "12.03.2026",
      "12/03/2026",
      "12-03-2026",
      "12 03 2026",
      "12.3.2026",
      "12032026",
      "2026-03-12",
      " 12.03.2026 ",
    ]) {
      expect(parseDay(s), s).toBe("2026-03-12");
    }
    // a two-digit year only when asked: while typing «12.03.20» is on its way to 2026
    expect(parseDay("12.3.26")).toBeNull();
    expect(parseDay("12.3.26", true)).toBe("2026-03-12");
    expect(parseDay("1.3.2026")).toBe("2026-03-01");
  });

  it("refuses days that do not exist and half-typed text", () => {
    for (const s of [
      "31.02.2026",
      "29.02.2026",
      "00.01.2026",
      "12.13.2026",
      "12.03",
      "12.03.202",
      "abc",
      "",
    ]) {
      expect(parseDay(s), s).toBeNull();
    }
    expect(parseDay("29.02.2028")).toBe("2028-02-29");
  });
});

describe("parseMonth", () => {
  it("reads a month", () => {
    for (const s of ["03.2026", "3.2026", "3/2026", "032026", "2026-03"])
      expect(parseMonth(s), s).toBe("2026-03");
    for (const s of ["13.2026", "00.2026", "03.20", "2026"]) expect(parseMonth(s), s).toBeNull();
    expect(parseMonth("3/26", true)).toBe("2026-03");
  });
});

describe("show", () => {
  it("turns ISO into day-first text and back to empty for junk", () => {
    expect(showDay("2026-03-12")).toBe("12.03.2026");
    expect(showMonth("2026-03")).toBe("03.2026");
    expect(showDay(null)).toBe("");
    expect(showDay("2026-03")).toBe("");
    expect(showMonth("")).toBe("");
  });
});

describe("maskDigits", () => {
  const day = [2, 2, 4];
  it("puts the dots in while digits are typed", () => {
    expect(maskDigits("1", day)).toBe("1");
    expect(maskDigits("120", day)).toBe("12.0");
    expect(maskDigits("12.034", day)).toBe("12.03.4");
    expect(maskDigits("12032026", day)).toBe("12.03.2026");
    expect(maskDigits("12.03.20261", day)).toBe("12.03.2026");
    expect(maskDigits("122026", [2, 4])).toBe("12.2026");
  });

  it("keeps a typed dot after a full group and leaves free-form text alone", () => {
    expect(maskDigits("12.", day)).toBe("12.");
    expect(maskDigits("12.03.", day)).toBe("12.03.");
    expect(maskDigits("1.3.26", day)).toBe("1.3.26");
    expect(maskDigits("2026-03-12", day)).toBe("2026-03-12");
  });

  it("puts the caret after the same digit", () => {
    expect(caretAfterDigits("12.0", 3)).toBe(4);
    expect(caretAfterDigits("12.03", 2)).toBe(3);
    expect(caretAfterDigits("12.03", 0)).toBe(0);
  });
});

describe("calendar arithmetic", () => {
  it("lays a month out in Monday-first weeks", () => {
    // 1 December 2026 is a Tuesday
    const weeks = monthWeeks("2026-12");
    expect(weeks[0]).toEqual([null, 1, 2, 3, 4, 5, 6]);
    expect(weeks.at(-1)).toEqual([28, 29, 30, 31, null, null, null]);
    // February 2027 starts on a Monday and has exactly four weeks
    expect(monthWeeks("2027-02")).toHaveLength(4);
  });

  it("moves months and days across year ends and short months", () => {
    expect(shiftMonthIso("2026-12", 1)).toBe("2027-01");
    expect(shiftMonthIso("2026-01", -1)).toBe("2025-12");
    expect(shiftDay("2026-12-31", 1)).toBe("2027-01-01");
    expect(shiftDay("2026-01-31", 0, 1)).toBe("2026-02-28");
    expect(shiftDay("2026-03-01", -1)).toBe("2026-02-28");
  });
});

describe("presets", () => {
  const today = "2026-12-12";
  it("offers past picks for a past field and drops what is out of bounds", () => {
    expect(dayPresets(today, "past", undefined, today).map((p) => p.value)).toEqual([
      "2026-12-12",
      "2026-12-11",
      "2026-12-01",
    ]);
    expect(dayPresets(today, "past", "2026-12-10", today).map((p) => p.key)).toEqual([
      "today",
      "yesterday",
    ]);
    expect(dayPresets("2026-12-01", "past").map((p) => p.key)).toEqual(["today", "yesterday"]); // the 1st is today
  });

  it("offers future picks and month picks", () => {
    expect(dayPresets(today, "future").map((p) => p.value)).toEqual([
      "2026-12-12",
      "2026-12-13",
      "2027-01-12",
    ]);
    expect(dayPresets(today, "none")).toEqual([]);
    expect(monthPresets(today, "2026-12").map((p) => p.value)).toEqual(["2026-12", "2027-01"]);
  });
});
