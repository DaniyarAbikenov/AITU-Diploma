import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { askConfirm } from "@/components/ui/confirm-dialog";

/** Everything the money numbers depend on: refreshed after every successful write. */
const MONEY_KEYS = [
  "challenge",
  "savingsStart",
  "path",
  "transactions",
  "accounts",
  "obligations",
  "planned",
  "income",
  "resilience",
  "balance",
  "txHistory",
  "dti",
  "loans",
  "smart",
  "notifications", // the bell: a payment marked paid or a category set leaves the list at once
  "feed", // the savings stream and the payday plan follow the same money
  "paydayPlan",
  "insightSettings",
  "insights",
  "calendar",
  "moneyPlan",
  "goals",
  "assets",
  "capital",
  "me",
  "monthEnd",
  "categories",
  "subcategories",
  "rules",
  "cushion",
  "debtPlan",
  "assets",
  "stress",
  "explain",
];

/** After a change that does not go through `useWrite`: everything the money numbers depend on is asked again. */
export const refreshMoney = (qc: QueryClient) =>
  MONEY_KEYS.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));

export function useWrite<A, R>(fn: (a: A) => Promise<R>, onDone: (r: R) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (r) => {
      MONEY_KEYS.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      onDone(r);
    },
  });
}

/** A yes/no question in the app's own window (see `askConfirm`); resolves to the answer. */
export const confirmed = (text: string) => askConfirm(text);
