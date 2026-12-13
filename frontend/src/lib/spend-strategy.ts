import type { Category, SpendPreset, SpendStrategies, SpendStrategyId } from "@/api/types";
import { formatMonth } from "./format";

/**
 * «Стратегия трат» is temporarily hidden in the UI (owner's request, Dec 2026). Code, API and data stay;
 * set to true to bring back the block on the limit screen and the essential/optional switch in categories.
 */
export const SPEND_STRATEGY_ENABLED = false;

/** The pace shown: the user's pick, else the normal one. Display only: every figure comes from the server. */
export function shownStrategy(s: SpendStrategies): SpendStrategyId {
  return s.chosen ?? "normal";
}

export function months(n: number): string {
  const a = Math.abs(n) % 100,
    b = a % 10;
  const word =
    a > 10 && a < 20 ? "месяцев" : b === 1 ? "месяц" : b >= 2 && b <= 4 ? "месяца" : "месяцев";
  return `${n} ${word}`;
}

/** What a pace means for the nearest goal, in words; null without a goal. */
export function goalLine(p: SpendPreset): string | null {
  const g = p.goal;
  if (!g) return null;
  if (!g.eta) return `Цель «${g.name}» без взносов не закроется.`;
  const when = formatMonth(g.eta);
  if (g.monthsEarlier === null)
    return `Цель «${g.name}»: ${when}, если откладывать то, что остаётся (сейчас ежемесячного взноса нет).`;
  if (g.monthsEarlier > 0)
    return `Цель «${g.name}»: ${when} — на ${months(g.monthsEarlier)} раньше плана.`;
  return `Цель «${g.name}»: ${when}, по плану.`;
}

/** The flag to send when the user switches a category: null when the switch lands on the default (nothing of the user's is kept). */
export function essentialSwitch(
  c: Pick<Category, "essential" | "essentialDefault">,
): boolean | null {
  const next = !c.essential;
  return next === !!c.essentialDefault ? null : next;
}
