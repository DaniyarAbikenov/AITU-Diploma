/** The currencies of the rate widget in the corner: the user's pick, kept in this browser. */
export const RATE_WIDGET_KEY = "navigator.rateWidget";
export const DEFAULT_PICKED = ["USD"];

/** The saved pick; anything broken gives the default, an empty list stays empty (the user took all away). */
export function pickedCurrencies(raw: string | null): string[] {
  if (raw === null) return DEFAULT_PICKED;
  try {
    const v: unknown = JSON.parse(raw);
    return Array.isArray(v) && v.every((c) => typeof c === "string" && /^[A-Z]{3}$/.test(c))
      ? v
      : DEFAULT_PICKED;
  } catch {
    return DEFAULT_PICKED;
  }
}

export function togglePicked(list: string[], currency: string): string[] {
  return list.includes(currency) ? list.filter((c) => c !== currency) : [...list, currency];
}
