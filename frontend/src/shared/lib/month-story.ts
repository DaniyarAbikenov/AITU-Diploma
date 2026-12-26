import { localeOf } from "@/shared/i18n/lang";
import type { StoryCard } from "@/shared/api/types";

const NBSP = "\u00a0";

/** How long one card stays before the next one (ms). */
export const CARD_MS = 6000;
/** A press shorter than this is a tap; a longer one is a hold, which only pauses. */
export const HOLD_MS = 250;
/** A swipe down this far (px) closes the story. */
export const SWIPE_CLOSE = 90;

const GENITIVE = [
  "января",
  "февраля",
  "марта",
  "апреля",
  "мая",
  "июня",
  "июля",
  "августа",
  "сентября",
  "октября",
  "ноября",
  "декабря",
];

/** "2026-09" -> "сентября": the month in the phrase «Итоги сентября готовы». */
export const monthGenitive = (period: string) => GENITIVE[Number(period.slice(5, 7)) - 1] ?? period;

/** The latest completed calendar month of a day ("2026-10-20" -> "2026-09"). */
export function lastClosedMonth(today: string): string {
  const y = Number(today.slice(0, 4));
  const m = Number(today.slice(5, 7));
  return m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, "0")}`;
}

/** The month the «Итоги месяца» button opens: the one chosen in the list if it is over, else the last one over. */
export function storyMonthFor(chosen: string | null, today: string): string {
  const closed = lastClosedMonth(today);
  return chosen && /^\d{4}-\d{2}$/.test(chosen) && chosen <= closed ? chosen : closed;
}

/** The big figure of a card: its value with the unit, never a sign made up by the screen. */
export function cardFigure(c: Pick<StoryCard, "value" | "unit">): string | null {
  if (c.value === null) return null;
  const n = new Intl.NumberFormat(localeOf(), { maximumFractionDigits: 2 }).format(c.value);
  if (c.unit === "%") return `${c.value > 0 ? "+" : ""}${n}%`;
  return c.unit ? `${n}${NBSP}${c.unit}` : n;
}

/** Whether the person asked the system for less motion. */
export const prefersReducedMotion = () =>
  typeof window !== "undefined" &&
  typeof window.matchMedia === "function" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;
