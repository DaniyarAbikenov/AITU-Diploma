import type { ScenarioItem, ScenarioKind } from "@/api/types";

export type Filters = {
  query: string;
  kind: ScenarioKind | "all";
  category: number | "all";
  onlyMine: boolean;
  onlyCalc: boolean;
  onlySpecialist: boolean;
};

export const NO_FILTERS: Filters = {
  query: "",
  kind: "all",
  category: "all",
  onlyMine: true,
  onlyCalc: false,
  onlySpecialist: false,
};

/** Lower case, "ё" as "е", one space: a search for "ремонт  двигателя" finds "Крупный ремонт двигателя". */
export const norm = (s: string) => s.toLowerCase().replaceAll("ё", "е").replace(/\s+/g, " ").trim();

/** The tags a scenario still needs: empty means it fits the profile (a scenario with no conditions fits everyone). */
export const missingTags = (s: Pick<ScenarioItem, "requires">, have: ReadonlySet<string>) =>
  s.requires.filter((t) => !have.has(t));

export function applyFilters(
  list: ScenarioItem[],
  f: Filters,
  have: ReadonlySet<string>,
): ScenarioItem[] {
  const words = norm(f.query).split(" ").filter(Boolean);
  return list.filter((s) => {
    if (f.kind !== "all" && s.kind !== f.kind) return false;
    if (f.category !== "all" && s.categoryNo !== f.category) return false;
    if (f.onlyCalc && !s.hasCalc) return false;
    if (f.onlySpecialist && !s.needsSpecialist) return false;
    if (f.onlyMine && missingTags(s, have).length > 0) return false;
    if (words.length) {
      const hay = norm(`${s.title} ${s.conditions}`);
      if (!words.every((w) => hay.includes(w))) return false;
    }
    return true;
  });
}

/** Number of active filters other than the default ones: shows when «reset» is worth a click. */
export const changed = (f: Filters) =>
  (Object.keys(NO_FILTERS) as (keyof Filters)[]).filter((k) => f[k] !== NO_FILTERS[k]).length;

const KEY = "navigator.scenarioTags";
/** Tags the person ticked by hand; they live only in this browser. */
export function readTags(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}
export function saveTags(tags: string[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(tags));
  } catch {
    /* private mode: the ticks stay for this visit only */
  }
}
