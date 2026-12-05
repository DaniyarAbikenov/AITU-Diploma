import { api } from "@/api/client";
import type { Obligation } from "@/api/types";
import { ru } from "@/i18n/ru";
import { todayIn } from "@/lib/safe-to-spend";
import { FormError } from "./forms";
import { confirmed, useWrite } from "./hooks";

const t = ru.paidMarks;

function useMark(notify: (m: string) => void) {
  return useWrite(
    ({ id, month, paid }: { id: string; month: string; paid: boolean }) =>
      api.markPaid(id, month, paid),
    () => notify(ru.crud.saved),
  );
}

/** Mark this month's payment as paid without an operation, or take the mark back. */
export function MarkPaidButton({ o, notify }: { o: Obligation; notify: (m: string) => void }) {
  const month = todayIn().slice(0, 7);
  const save = useMark(notify);
  const marked = !!o.markedPaid?.includes(month);
  if (!o.confirmed || o.rejected || (!marked && o.leftByMonth?.[month] === 0)) return null;
  if (o.endsAt && month > o.endsAt) return null;
  return (
    <>
      <button
        type="button"
        className="nav-text-button"
        disabled={save.isPending}
        onClick={() =>
          (marked || confirmed(t.confirm(o.name))) &&
          save.mutate({ id: o.id, month, paid: !marked })
        }
      >
        {marked ? t.unmark : t.mark}
      </button>
      <FormError error={save.error} />
    </>
  );
}
