/** Words and steps of the subcategory screens; the numbers come from the server. */
import type { SubChip, SubLine } from "@/shared/api/types";

export type Levels = Record<string, number>;

/** A tap: not chosen → «беру» → «больше всего» → not chosen. Only one line carries the star. */
export function nextLevel(levels: Levels, id: string): Levels {
  const next = ((levels[id] ?? 0) + 1) % 3;
  const others = Object.fromEntries(
    Object.entries(levels).map(([k, v]) => [k, next === 2 && v === 2 ? 1 : v]),
  );
  return { ...others, [id]: next };
}

/** «62%» for a fact, «~40–55%» for an estimate (rounded to fives: no false precision). */
export function percentText(line: Pick<SubLine, "share" | "low" | "high" | "source">): string {
  if (line.source === "data") return `${Math.round(line.share * 100)}%`;
  const low = Math.floor(line.low * 20) * 5;
  const high = Math.ceil(line.high * 20) * 5;
  return low === high ? `~${low}%` : `~${low}–${high}%`;
}

/** «Сколько за раз» is asked about two chosen lines at most, the starred one first, only where a sum makes sense. */
export function ticketChips(chips: SubChip[], levels: Levels): SubChip[] {
  return chips
    .filter((c) => (levels[c.id] ?? 0) > 0 && c.typical)
    .sort((a, b) => (levels[b.id] ?? 0) - (levels[a.id] ?? 0))
    .slice(0, 2);
}

/** Three quick sums around the typical one, or around what the statement shows. */
export function quickSums(chip: SubChip): number[] {
  const middle = chip.hint ? (chip.hint[0]! + chip.hint[1]!) / 2 : (chip.typical ?? 0);
  if (!middle) return [];
  const step = middle < 1000 ? 50 : middle < 10000 ? 100 : 1000;
  return [
    ...new Set([0.7, 1, 1.4].map((k) => Math.max(step, Math.round((middle * k) / step) * step))),
  ];
}
