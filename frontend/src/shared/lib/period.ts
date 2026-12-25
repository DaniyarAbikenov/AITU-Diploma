import { daysInMonth, shiftDay, shiftMonthIso } from "./date-input";

export type Period = { from: string; to: string };
export type PeriodPreset =
  "thisMonth" | "nextMonth" | "days30" | "days90" | "prevMonth" | "last30" | "last90";

const monthEnd = (ym: string) =>
  `${ym}-${String(daysInMonth(+ym.slice(0, 4), +ym.slice(5, 7))).padStart(2, "0")}`;

/** The dates a quick button puts into the two fields. */
export function presetPeriod(kind: PeriodPreset, today: string, past = false): Period {
  const ym = today.slice(0, 7);
  switch (kind) {
    case "thisMonth":
      return { from: `${ym}-01`, to: past && monthEnd(ym) > today ? today : monthEnd(ym) };
    case "nextMonth": {
      const next = shiftMonthIso(ym, 1);
      return { from: `${next}-01`, to: monthEnd(next) };
    }
    case "days30":
      return { from: today, to: shiftDay(today, 30) };
    case "days90":
      return { from: today, to: shiftDay(today, 90) };
    // for histories: the days end today, a month ahead of today is not there yet
    case "prevMonth": {
      const prev = shiftMonthIso(ym, -1);
      return { from: `${prev}-01`, to: monthEnd(prev) };
    }
    case "last30":
      return { from: shiftDay(today, -29), to: today };
    case "last90":
      return { from: shiftDay(today, -89), to: today };
  }
}

/** What is wrong with the pair, "" if nothing: both days, from not after to, and the optional length limit. */
export function periodProblem(p: Period, maxDays?: number): "" | "empty" | "order" | "long" {
  if (!p.from || !p.to) return "empty";
  if (p.from > p.to) return "order";
  if (maxDays && (Date.parse(p.to) - Date.parse(p.from)) / 86_400_000 > maxDays) return "long";
  return "";
}

export const samePeriod = (a: Period, b: Period) => a.from === b.from && a.to === b.to;
