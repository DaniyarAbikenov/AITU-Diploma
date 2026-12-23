import { useState } from "react";
import { api } from "@/shared/api/client";
import type { LoanQuestion } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { Select } from "@/shared/ui/select";
import { useWrite } from "@/shared/ui/hooks";
import { FormError } from "@/features/forms";

const t = ru.loanAsk;

/** Payments of a statement that fit several loans alike: the person picks the loan, nothing is guessed. */
export function LoanQuestions({ items }: { items: LoanQuestion[] }) {
  const [answered, setAnswered] = useState<Set<string>>(new Set());
  const pick = useWrite(
    ({ loan, tx }: { loan: string; tx: string }) => api.pickPayment(loan, tx),
    () => undefined,
  );
  const left = items.filter((x) => !answered.has(x.transactionId));
  if (!left.length) return null;
  return (
    <div className="nav-note" aria-label={t.title(left.length)}>
      <p>
        <strong>{t.title(left.length)}</strong>
      </p>
      <p className="nav-small">{t.hint}</p>
      {left.map((x) => (
        <div className="nav-live-row" key={x.transactionId}>
          <div>
            {formatDay(x.date)} · {x.merchant}
          </div>
          <strong>{money(x.amount)}</strong>
          <Select
            aria-label={t.pick}
            defaultValue=""
            disabled={pick.isPending}
            onChange={(e) => {
              const loan = e.target.value;
              if (!loan) return;
              pick.mutate(
                { loan, tx: x.transactionId },
                { onSuccess: () => setAnswered((s) => new Set(s).add(x.transactionId)) },
              );
            }}
          >
            <option value="" disabled>
              {t.pick}
            </option>
            {x.loans.map((l) => (
              <option key={l.id} value={l.id}>
                {t.option(l.name, money(l.payment), l.debtLeft == null ? null : money(l.debtLeft))}
              </option>
            ))}
          </Select>
        </div>
      ))}
      <FormError error={pick.error} />
    </div>
  );
}
