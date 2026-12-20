/**
 * Subcategories without a backend (tests and the mock mode): a small catalogue for cafés, answers kept in memory,
 * shares taken from the answers only. The real estimate lives on the server.
 */
import { db, listCategories } from "./mock";
import type * as T from "./types";

const base: [string, string, string, number][] = [
  ["coffee", "☕", "Кофе и напитки", 1500],
  ["fastfood", "🍔", "Фастфуд", 2800],
  ["delivery", "🛵", "Доставка еды", 6500],
];
let own: T.Subcategory[] = [];
const hidden = new Set<string>();
const said = new Map<string, T.SubChoice[]>();

const list = (category: string): T.Subcategory[] => [
  ...(category === "cafe"
    ? base.map(([key, emoji, label]) => ({
        id: `cafe.${key}`,
        category,
        label,
        emoji,
        custom: false,
        hidden: hidden.has(`cafe.${key}`),
        keywords: [],
      }))
    : []),
  ...own.filter((x) => x.category === category),
];
const spentIn = (category: string) =>
  db.transactions
    .filter((t) => t.categoryId === category && t.amount < 0)
    .reduce((sum, t) => sum - t.amount, 0);

export const groups = (): T.SubcategoryGroup[] =>
  listCategories().map((c) => ({ category: c.id, subcategories: list(c.id) }));
export function add(category: string, label: string, keywords: string[]): T.Subcategory {
  const item = {
    id: `u:${own.length + 1}`,
    category,
    label,
    emoji: "•",
    custom: true,
    hidden: false,
    keywords,
  };
  own = [...own, item];
  return item;
}
export function update(id: string, p: { label?: string; hidden?: boolean }) {
  if (p.hidden === true) hidden.add(id);
  if (p.hidden === false) hidden.delete(id);
  own = own.map((x) =>
    x.id === id ? { ...x, label: p.label ?? x.label, hidden: p.hidden ?? x.hidden } : x,
  );
  return list(
    id.startsWith("u:") ? (own.find((x) => x.id === id)?.category ?? "") : id.split(".")[0]!,
  ).find((x) => x.id === id)!;
}
export function remove(id: string) {
  own = own.filter((x) => x.id !== id);
  return { ok: true };
}
export function breakdown(category: string): T.SubBreakdown {
  const monthly = spentIn(category);
  const choices = said.get(category) ?? [];
  const weight = (id: string) =>
    ({ 2: 3, 1: 2 })[choices.find((c) => c.subId === id)?.level ?? 0] ?? 0.5;
  const visible = list(category).filter((x) => !x.hidden);
  const total = visible.reduce((sum, x) => sum + weight(x.id), 0) || 1;
  const lines = monthly
    ? visible
        .map((x): T.SubLine => {
          const share = weight(x.id) / total;
          return {
            subId: x.id,
            label: x.label,
            emoji: x.emoji,
            share,
            low: share * 0.8,
            high: Math.min(1, share * 1.2),
            amount: Math.round(share * monthly),
            factShare: 0,
            source: choices.length ? "answers" : "typical",
            places: [],
            ticket: null,
            visits: null,
          };
        })
        .sort((a, b) => b.share - a.share)
    : [];
  return {
    category,
    months: 3,
    monthly,
    ops: db.transactions.filter((t) => t.categoryId === category).length,
    hasSubcategories: !!visible.length,
    answered: !!choices.length,
    top: choices.find((c) => c.level === 2)?.subId ?? null,
    restShare: 0,
    unnamedOps: 0,
    unknownOps: 0,
    lines,
  };
}
export function card(category: string): T.SubCard {
  const name = listCategories().find((c) => c.id === category)?.name ?? category;
  return {
    category,
    name,
    monthly: spentIn(category),
    firstChips: 6,
    places: [],
    chips: list(category)
      .filter((x) => !x.hidden)
      .map((x) => ({
        id: x.id,
        label: x.label,
        emoji: x.emoji,
        custom: x.custom,
        level: 0,
        ticket: null,
        typical: base.find(([key]) => x.id === `cafe.${key}`)?.[3] ?? null,
        hint: null,
      })),
  };
}
export const next = (_shown: number): { card: T.SubCard | null } => ({ card: null });
export function answer(category: string, choices: T.SubChoice[]) {
  said.set(category, choices);
  return { ok: true };
}
export const skip = (_category: string) => ({ ok: true });
export const notThis = (_category: string, _subId: string) => ({ ok: true });
export const bind = (_merchant: string, _subId: string | null) => ({ ok: true });
