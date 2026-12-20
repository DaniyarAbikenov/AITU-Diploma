/**
 * Common yearly mandatory payments offered as checkboxes on «Платежи и доходы». Each becomes a yearly mandatory planned
 * expense; the server gives it a sinking fund («копилка», backend services/sinking.py) by itself.
 */
import type { PlannedIn, PlannedPayment } from "@/shared/api/types";

export interface YearlyPreset {
  id: string;
  name: string;
  category: string | null;
}

export const YEARLY_PRESETS: YearlyPreset[] = [
  { id: "tuition", name: "Обучение", category: "education" },
  { id: "insurance", name: "Страховка", category: null },
  { id: "property_tax", name: "Налог на имущество", category: "taxes" },
  { id: "vehicle_tax", name: "Налог на транспорт", category: "taxes" },
  { id: "inspection", name: "Техосмотр", category: "transport" },
];

const norm = (s: string) => s.trim().toLocaleLowerCase("ru");

/** Presets already in the plan (by name, as a yearly expense that is not cancelled). */
export function presentPresets(planned: PlannedPayment[]): Set<string> {
  const names = new Set(
    planned
      .filter((p) => p.repeat === "yearly" && p.direction === "expense" && p.status !== "cancelled")
      .map((p) => norm(p.name)),
  );
  return new Set(YEARLY_PRESETS.filter((x) => names.has(norm(x.name))).map((x) => x.id));
}

export interface PresetValue {
  amount: number | null;
  dueOn: string | null;
}

/**
 * The planned items to create from the checked presets. A checked preset without an amount above zero or a date is
 * not guessed: it is returned in `missing`, and nothing is created until the user fills it in.
 */
export function plannedFromPresets(
  checked: string[],
  values: Record<string, PresetValue>,
): { items: PlannedIn[]; missing: string[] } {
  const items: PlannedIn[] = [];
  const missing: string[] = [];
  for (const id of checked) {
    const preset = YEARLY_PRESETS.find((x) => x.id === id);
    if (!preset) continue;
    const v = values[id];
    if (!v || v.amount === null || !(v.amount > 0) || !v.dueOn) {
      missing.push(preset.name);
      continue;
    }
    items.push({
      name: preset.name,
      direction: "expense",
      amount: v.amount,
      dueOn: v.dueOn,
      repeat: "yearly",
      mandatory: true,
      movable: false,
      category: preset.category,
    });
  }
  return { items, missing };
}
