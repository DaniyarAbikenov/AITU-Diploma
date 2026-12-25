import { useState } from "react";
import type { IncomeSource } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { pendingIncomes } from "@/entities/income";
import { ConfirmIncomeDialog } from "./ConfirmIncome";

const t = ru.live.forecast.confirmIncome;

/** Above the forecast: income found in the statements and not confirmed yet. The probabilities are less accurate on
 * it (backtest: Brier 0.236 against about 0.15 with confirmed income), so the first thing to do is to confirm it. */
export function ConfirmIncomeHint({
  incomes,
  asOf,
  notify,
}: {
  incomes: IncomeSource[];
  asOf: string;
  notify: (m: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const pending = pendingIncomes(incomes, asOf);
  if (!pending.length) return null;
  return (
    <>
      <p className="nav-small" role="status">
        {t.text(pending.length)}{" "}
        <button type="button" className="nav-text-button" onClick={() => setOpen(true)}>
          {t.action}
        </button>
      </p>
      {open && (
        <ConfirmIncomeDialog
          incomes={incomes}
          asOf={asOf}
          onClose={() => setOpen(false)}
          notify={notify}
        />
      )}
    </>
  );
}
