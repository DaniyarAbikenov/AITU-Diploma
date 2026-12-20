/** Typing an amount: the field shows "3 000 000" while the value stays the plain number string "3000000". */

export interface AmountRules {
  /** digits after the separator: 0 for whole tenge */
  decimals: number;
  negative: boolean;
}

/** The raw number string of what was typed: spaces and letters dropped, "," read as ".", no extra dots or minus signs. */
export function cleanAmount(text: string, { decimals, negative }: AmountRules): string {
  let minus = false;
  let int = "";
  let frac: string | null = null;
  for (const ch of text.replace(",", ".")) {
    if (ch >= "0" && ch <= "9") {
      if (frac === null) int += ch;
      else if (frac.length < decimals) frac += ch;
    } else if (ch === "-" && negative && !minus && int === "" && frac === null) minus = true;
    else if (ch === "." && decimals > 0 && frac === null) frac = "";
  }
  int = int.replace(/^0+(?=\d)/, "");
  return (minus ? "-" : "") + int + (frac === null ? "" : "." + frac);
}

/** "3000000.5" → "3 000 000,5": groups of three digits, a comma before the fraction. */
export function formatAmount(raw: string): string {
  const minus = raw.startsWith("-") ? "-" : "";
  const [int, frac] = raw.replace("-", "").split(".");
  return minus + int.replace(/\B(?=(\d{3})+(?!\d))/g, " ") + (frac === undefined ? "" : "," + frac);
}

/** Where the caret goes in the shown text so it stays after the same typed characters (spaces do not count). */
export function caretIn(shown: string, typedBefore: number): number {
  if (typedBefore <= 0) return 0;
  let seen = 0;
  for (let i = 0; i < shown.length; i++) {
    if (shown[i] !== " ") seen++;
    if (seen === typedBefore) return i + 1;
  }
  return shown.length;
}

/** The value of a number or a number string as the raw string the field keeps; "" for nothing. */
export function toRaw(v: string | number | null | undefined): string {
  if (v === null || v === undefined || v === "") return "";
  const n = typeof v === "number" ? v : Number(String(v).replace(/\s/g, "").replace(",", "."));
  return Number.isFinite(n) ? String(n) : "";
}
