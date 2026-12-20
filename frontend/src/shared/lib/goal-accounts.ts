import type { Account, Goal } from "@/shared/api/types";

/** One choice of "Где лежат деньги" for a goal. */
export type GoalAccountOption = {
  id: string;
  label: string;
  /** Linked to another goal: one account counts for one goal only. */
  takenBy: string | null;
};

const ORDER: Record<string, number> = { deposit: 0, savings: 1, current: 2, cash: 3 };

/** Accounts a goal is linked to. */
export function goalAccountIds(goals: Pick<Goal, "accountId">[]): Set<string> {
  return new Set(goals.flatMap((g) => (g.accountId ? [g.accountId] : [])));
}

/** Money for a goal: a savings or deposit account that a goal is linked to (server: accounts.for_goal). It stays in
 * capital but is out of «можно тратить», and putting money in is never spending. */
export function forGoal(a: Pick<Account, "id" | "kind">, linked: Set<string>): boolean {
  return (a.kind === "savings" || a.kind === "deposit") && linked.has(a.id);
}

/** In «можно тратить» (server: accounts.is_liquid): current and cash accounts, and a deposit that is neither
 * «накопительный» nor linked to a goal (only its open part counts, see availableKzt). */
export function isLiquid(a: Pick<Account, "id" | "kind">, linked: Set<string>): boolean {
  return a.kind === "current" || a.kind === "cash" || (a.kind === "deposit" && !linked.has(a.id));
}

/** Accounts for a goal: deposits and savings first (where goal money usually lies), then the rest by name.
 * An account already linked to another goal stays in the list but is marked, so the person sees why. */
export function goalAccountOptions(
  accounts: Account[],
  goals: Pick<Goal, "id" | "name" | "accountId">[],
  goalId?: string,
): GoalAccountOption[] {
  const taken = new Map<string, string>();
  for (const g of goals) if (g.accountId && g.id !== goalId) taken.set(g.accountId, g.name);
  const rank = (a: Account) => ORDER[a.kind ?? ""] ?? 4;
  return [...accounts]
    .sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name, "ru"))
    .map((a) => ({
      id: a.id,
      label: `${a.bank} · ${a.name}${a.currency !== "KZT" ? ` (${a.currency})` : ""}`,
      takenBy: taken.get(a.id) ?? null,
    }));
}
