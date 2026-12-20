/**
 * Dates typed by hand: «12.03.2026», «12032026», «1.3.26» and ISO all read as 2026-03-12; months as «03.2026».
 * The field shows the day-first text, the form gets ISO (YYYY-MM-DD / YYYY-MM), like the native date input did.
 */

const pad = (n: number) => String(n).padStart(2, "0");

export const isoDay = (y: number, m: number, d: number) => `${y}-${pad(m)}-${pad(d)}`;
export const isoMonth = (y: number, m: number) => `${y}-${pad(m)}`;

export function daysInMonth(y: number, m: number): number {
  return new Date(Date.UTC(y, m, 0)).getUTCDate();
}

/** two-digit years are this century: 26 -> 2026 */
const fullYear = (y: string) => (y.length === 2 ? 2000 + Number(y) : Number(y));

function validDay(y: number, m: number, d: number): string | null {
  if (!(y >= 1900 && y <= 2200) || !(m >= 1 && m <= 12) || !(d >= 1 && d <= daysInMonth(y, m)))
    return null;
  return isoDay(y, m, d);
}

/**
 * «12.03.2026», «12/3/2026», «12-03-2026», «12032026», «2026-03-12» -> "2026-03-12"; anything else (31.02 too) -> null.
 * A two-digit year («12.3.26») is read only with `short`: while typing, «12.03.20» is on its way to 2026, not 2020.
 */
export function parseDay(text: string, short = false): string | null {
  const s = text.trim();
  const year = short ? "(\\d{4}|\\d{2})" : "(\\d{4})";
  let m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(s);
  if (m) return validDay(+m[1], +m[2], +m[3]);
  m = new RegExp(`^(\\d{1,2})[./\\-\\s](\\d{1,2})[./\\-\\s]${year}$`).exec(s);
  if (m) return validDay(fullYear(m[3]), +m[2], +m[1]);
  m = /^(\d{2})(\d{2})(\d{4})$/.exec(s);
  if (m) return validDay(+m[3], +m[2], +m[1]);
  return null;
}

/** «03.2026», «3/2026», «032026», «2026-03» -> "2026-03"; «3/26» with `short` */
export function parseMonth(text: string, short = false): string | null {
  const s = text.trim();
  const year = short ? "(\\d{4}|\\d{2})" : "(\\d{4})";
  let m: RegExpExecArray | null;
  let y: number, mo: number;
  if ((m = /^(\d{4})-(\d{1,2})$/.exec(s))) [y, mo] = [+m[1], +m[2]];
  else if ((m = new RegExp(`^(\\d{1,2})[./\\-\\s]${year}$`).exec(s)))
    [y, mo] = [fullYear(m[2]), +m[1]];
  else if ((m = /^(\d{2})(\d{4})$/.exec(s))) [y, mo] = [+m[2], +m[1]];
  else return null;
  return y >= 1900 && y <= 2200 && mo >= 1 && mo <= 12 ? isoMonth(y, mo) : null;
}

/** "2026-03-12" -> "12.03.2026" */
export function showDay(iso: string | null | undefined): string {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return "";
  return `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}`;
}

/** "2026-03" -> "03.2026" */
export function showMonth(ym: string | null | undefined): string {
  if (!ym || !/^\d{4}-\d{2}$/.test(ym)) return "";
  return `${ym.slice(5, 7)}.${ym.slice(0, 4)}`;
}

/**
 * Puts the dots in while digits are typed (a phone keypad has none): «1203» -> «12.03», «12032026» -> «12.03.2026».
 * Text typed with its own separators («1.3.26») is left alone. `groups` is [2, 2, 4] for a day, [2, 4] for a month.
 */
export function maskDigits(text: string, groups: number[]): string {
  // digits, and dots only where the mask itself puts them (a digit typed into «12.03» makes «12.034» -> «12.03.4»)
  const shaped = /^[\d.]*$/.test(text) && dotsWhereTheMaskPutsThem(text, groups);
  if (!shaped) return text;
  const max = groups.reduce((a, b) => a + b, 0);
  const digits = text.replace(/\D/g, "").slice(0, max);
  let out = "";
  let at = 0;
  for (const [i, g] of groups.entries()) {
    const part = digits.slice(at, at + g);
    at += g;
    if (!part) break;
    out += (i ? "." : "") + part;
  }
  // a dot the person typed right after a full group stays, so «12.» does not jump back to «12»
  if (text.endsWith(".") && !out.endsWith(".") && boundaries(groups).includes(out.length))
    out += ".";
  return out;
}

/** text lengths at which a group is full: [2, 5] for a day */
function boundaries(groups: number[]): number[] {
  const out: number[] = [];
  let len = 0;
  for (const g of groups.slice(0, -1)) {
    len += g + (out.length ? 1 : 0);
    out.push(len);
  }
  return out;
}

function dotsWhereTheMaskPutsThem(text: string, groups: number[]): boolean {
  const at = boundaries(groups);
  return [...text].every((ch, i) => ch !== "." || at.includes(i));
}

/** where the caret goes after masking: after the same number of digits as before it */
export function caretAfterDigits(masked: string, digitsBefore: number): number {
  if (digitsBefore <= 0) return 0;
  let seen = 0;
  for (let i = 0; i < masked.length; i++) {
    if (/\d/.test(masked[i]) && ++seen === digitsBefore) {
      // step over a dot the mask put right after the digit
      return masked[i + 1] === "." ? i + 2 : i + 1;
    }
  }
  return masked.length;
}

/** Monday-first weeks of a month: day numbers, null for the cells before the 1st and after the last day. */
export function monthWeeks(ym: string): (number | null)[][] {
  const y = +ym.slice(0, 4);
  const m = +ym.slice(5, 7);
  const lead = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7;
  const cells: (number | null)[] = Array(lead).fill(null);
  for (let d = 1; d <= daysInMonth(y, m); d++) cells.push(d);
  while (cells.length % 7) cells.push(null);
  const weeks: (number | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
  return weeks;
}

export function shiftMonthIso(ym: string, n: number): string {
  const y = +ym.slice(0, 4);
  const m = +ym.slice(5, 7) - 1 + n;
  return isoMonth(y + Math.floor(m / 12), (((m % 12) + 12) % 12) + 1);
}

/** a day n days away, the day of month clamped: shiftDay("2026-01-31", 0, 1) -> "2026-02-28" */
export function shiftDay(iso: string, days: number, months = 0): string {
  const ym = shiftMonthIso(iso.slice(0, 7), months);
  const y = +ym.slice(0, 4);
  const m = +ym.slice(5, 7);
  const d = Math.min(+iso.slice(8, 10), daysInMonth(y, m));
  const t = Date.UTC(y, m - 1, d) + days * 86_400_000;
  return new Date(t).toISOString().slice(0, 10);
}

/** ISO strings compare as text; an empty bound does not limit */
export const within = (v: string, min?: string, max?: string) =>
  !(min && v < min) && !(max && v > max);

export type PresetKey =
  | "today"
  | "yesterday"
  | "first"
  | "tomorrow"
  | "monthAhead"
  | "lastMonth"
  | "thisMonth"
  | "nextMonth";
export type Preset = { key: PresetKey; value: string };
export type PresetKind = "past" | "future" | "none";

/**
 * Quick picks under the calendar. Past fields (an operation, a balance date) get today, yesterday and the 1st;
 * future ones (a due date, a freeze) get today, tomorrow and a month ahead. Picks outside min/max are dropped.
 */
export function dayPresets(today: string, kind: PresetKind, min?: string, max?: string): Preset[] {
  const list: Preset[] =
    kind === "past"
      ? [
          { key: "today", value: today },
          { key: "yesterday", value: shiftDay(today, -1) },
          { key: "first", value: today.slice(0, 8) + "01" },
        ]
      : kind === "future"
        ? [
            { key: "today", value: today },
            { key: "tomorrow", value: shiftDay(today, 1) },
            { key: "monthAhead", value: shiftDay(today, 0, 1) },
          ]
        : [];
  const seen = new Set<string>();
  return list.filter((p) => within(p.value, min, max) && !seen.has(p.value) && seen.add(p.value));
}

export function monthPresets(today: string, min?: string, max?: string): Preset[] {
  const now = today.slice(0, 7);
  const list: Preset[] = [
    { key: "lastMonth", value: shiftMonthIso(now, -1) },
    { key: "thisMonth", value: now },
    { key: "nextMonth", value: shiftMonthIso(now, 1) },
  ];
  return list.filter((p) => within(p.value, min, max));
}
