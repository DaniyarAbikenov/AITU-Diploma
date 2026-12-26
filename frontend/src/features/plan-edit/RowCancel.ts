import { api } from "@/shared/api/client";
import type { Transaction } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { confirmed, useWrite } from "@/shared/ui/hooks";

/**
 * Cancelling from the row itself, without a trip to the payments list or the operations.
 * A planned payment is only marked cancelled (it can be brought back there); a manual expense is deleted for good, so it asks first.
 */
export function useRowCancel(notify: (m: string) => void) {
  const planned = useWrite(
    (id: string) => api.updatePlanned(id, { cancelled: true }),
    () => notify(ru.crud.payments.cancelled),
  );
  const expense = useWrite(
    (id: string) => api.deleteTx(id),
    () => notify(ru.crud.deleted),
  );
  return {
    planned: (id: string) => planned.mutate(id),
    expense: async (t: Transaction) =>
      (await confirmed(ru.crud.tx.deleteConfirm(t.merchant))) && expense.mutate(t.id),
    error: planned.error || expense.error,
  };
}
