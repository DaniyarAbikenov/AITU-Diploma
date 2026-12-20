import { z } from "zod";
import {
  DEMO_DATE,
  initialNavigator,
  updateNavigator,
  type NavigatorAction,
  type NavigatorState,
} from "@/shared/lib/navigator";
import { addDays } from "@/shared/lib/safe-to-spend";
const KEY = "financial-life-navigator-v1";
const money = z.number().int().min(0).max(1e12);
const isoDate = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/)
  .refine((d) => !Number.isNaN(Date.parse(d)) && new Date(d).toISOString().slice(0, 10) === d);
const shared = z.object({
  name: z.string().min(1).max(80),
  income: money.positive(),
  essential: money.positive(),
  hours: money.positive().max(744),
  openingChecking: money,
  openingSavings: money,
  goals: z.array(
    z.object({
      id: z.string(),
      name: z.string(),
      target: money.positive(),
      saved: money,
      monthly: money.positive(),
      kind: z.enum(["home", "car", "reserve", "other"]),
    }),
  ),
  transactions: z.array(
    z.object({
      id: z.string(),
      date: z.string(),
      name: z.string(),
      amount: money.positive(),
      category: z.string(),
      kind: z.enum(["income", "expense", "transfer"]),
      goalId: z.string().optional(),
    }),
  ),
  completed: z.array(z.string()),
  strategy: z.enum(["parallel", "reserve"]),
  dismissed: z.boolean(),
});
const schema = shared.extend({
  version: z.literal(2),
  nextSalaryDate: isoDate.refine((d) => d > DEMO_DATE && d <= addDays(DEMO_DATE, 62)),
  payments: z
    .array(
      z.object({
        id: z.string(),
        name: z.string().min(1).max(80),
        amount: money.positive(),
        firstDate: isoDate.refine((d) => d >= DEMO_DATE),
      }),
    )
    .max(100),
});
/**
 * Version 1 kept a fixed obligations total and a day count, with no dated payments behind them.
 * Neither was editable, so the demo schedule replaces the total; everything the user entered stays.
 */
const legacy = shared
  .extend({
    version: z.literal(1),
    committed: money,
    daysToSalary: z.number().int().min(1).max(31),
  })
  .transform(({ committed: _total, daysToSalary, ...rest }) => ({
    ...rest,
    version: 2 as const,
    nextSalaryDate: addDays(DEMO_DATE, daysToSalary),
    payments: initialNavigator().payments,
  }));
const DAMAGED = "Сохранённое демо повреждено. Можно сбросить только данные навигатора.";
// Browser-only storage is deliberately separate from connected bank accounts.
export function readNavigator(): NavigatorState {
  if (typeof window === "undefined") return initialNavigator();
  const raw = window.localStorage.getItem(KEY);
  if (!raw) return initialNavigator();
  let json: unknown;
  try {
    json = JSON.parse(raw);
  } catch {
    throw new Error(DAMAGED);
  }
  const parsed = z.union([schema, legacy]).safeParse(json);
  if (!parsed.success) throw new Error(DAMAGED);
  return parsed.data;
}
export function mutateNavigator(a: NavigatorAction) {
  const s = updateNavigator(readNavigator(), a);
  window.localStorage.setItem(KEY, JSON.stringify(s));
  return s;
}
export function resetNavigator() {
  const s = initialNavigator();
  window.localStorage.setItem(KEY, JSON.stringify(s));
  return s;
}
