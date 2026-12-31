import { offMonths } from "@/shared/lib/season";
import { useState } from "react";
import { Pencil, Plus, Receipt, Trash2 } from "lucide-react";
import { api } from "@/shared/api/client";
import type { Decision, IncomeSource } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { todayIn } from "@/shared/lib/safe-to-spend";
import { anchorId, objectAnchor } from "@/shared/lib/nav-target";
import { formatMonth } from "@/shared/lib/navigator-live";
import { compact, money, moneyIn } from "@/shared/model/model";
import { inTenge, isForeign } from "@/shared/lib/plan-currency";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { ReceiptLines, ReceiptsDialog } from "@/features/income";
import { IncomeShares } from "@/features/plan-edit";
import { DecisionPill, FoundNote, DecisionButtons, InTenge } from "./decision";

const t = ru.live.calendar;

const p = ru.crud.payments;

const incomeAmount = (i: IncomeSource) =>
  i.amountMin != null && i.amountMax != null
    ? isForeign(i)
      ? t.range(moneyIn(i.amountMin, i.currency), moneyIn(i.amountMax, i.currency))
      : t.range(compact(i.amountMin), compact(i.amountMax))
    : moneyIn(i.amount, i.currency);

/** Income payouts (two a month and an amount range are allowed). */
export function IncomesPanel({
  incomes,
  onEdit,
  notify,
  month = todayIn().slice(0, 7),
}: {
  incomes: IncomeSource[];
  onEdit: (i: IncomeSource | "new") => void;
  notify: (m: string) => void;
  /** the month the amounts are shown for (YYYY-MM) */
  month?: string;
}) {
  const now = month === todayIn().slice(0, 7);
  const decide = useWrite(
    ({ id, d }: { id: string; d: Decision }) => api.decideIncome(id, d),
    () => notify(ru.crud.saved),
  );
  const remove = useWrite(
    (id: string) => api.deleteIncome(id),
    () => notify(ru.crud.deleted),
  );
  const [receiving, setReceiving] = useState<string | null>(null);
  return (
    <Panel
      anchor="incomes"
      title={t.incomesTitle}
      action={
        <button className="nav-primary" onClick={() => onEdit("new")}>
          <Plus size={16} /> {t.addIncome}
        </button>
      }
    >
      <IncomeShares incomes={incomes} month={month} />
      <FoundNote rows={incomes} hint={ru.paymentIcons.income.foundHint} />
      {incomes.length ? (
        <div className="nav-live-list">
          {incomes.map((i) => {
            // an income that ended before the month, or that the season switches off, brings nothing in it
            const ended = !!i.endsAt && i.endsAt < month;
            const off = !ended && !now && i.monthly?.[month] === 0;
            const shown = !now && i.monthly?.[month] != null && !ended ? i.monthly[month] : null;
            return (
              <div
                className="nav-live-row nav-row-split"
                key={i.id}
                id={anchorId(objectAnchor("income", i.id))}
              >
                <div>
                  <strong>{i.name}</strong>{" "}
                  <DecisionPill r={i} labels={ru.live.home.incomeStatus} />
                  {i.kind && i.kind !== "salary" && (
                    <span className="nav-pill">{ru.incomeKind[i.kind]}</span>
                  )}
                  <p className="nav-small">
                    {i.dayFrom ? t.monthlyRange(i.dayFrom, i.dayOfMonth) : t.monthly(i.dayOfMonth)}
                    {i.endsAt ? ` · ${ru.season.until(formatMonth(i.endsAt))}` : ""}
                    {offMonths(i.season).length
                      ? ` · ${ru.season.without(offMonths(i.season).join(", "))}`
                      : ""}
                  </p>
                  <ReceiptLines source={i} max={1} />
                </div>
                <strong className="nav-positive">
                  {ended || off ? (
                    <span className="nav-small">{ended ? t.incomeEnded : t.incomeOff}</span>
                  ) : shown != null ? (
                    <>
                      +{moneyIn(shown, i.currency)}
                      <InTenge item={i} amount={shown} />
                    </>
                  ) : i.amountMin != null && i.amountMax != null ? (
                    <>
                      {incomeAmount(i)}
                      {isForeign(i) && !!i.rate && (
                        <span className="nav-small">
                          {" "}
                          ≈{" "}
                          {t.range(
                            money(Math.round(inTenge(i, i.amountMin))),
                            money(Math.round(inTenge(i, i.amountMax))),
                          )}
                        </span>
                      )}
                    </>
                  ) : (
                    <>
                      +{incomeAmount(i)}
                      <InTenge item={i} amount={i.amount} />
                    </>
                  )}
                </strong>
                <div className="nav-actions">
                  <DecisionButtons
                    r={i}
                    busy={decide.isPending}
                    decide={(d) => decide.mutate({ id: i.id, d })}
                    c={ru.paymentIcons.income}
                  />
                  {!i.rejected && (
                    <IconAction
                      icon={Receipt}
                      label={`${ru.receipts.open}${i.receipts?.length ? ` (${i.receipts.length})` : ""}`}
                      tip={ru.paymentIcons.receiptsTip}
                      onClick={() => setReceiving(i.id)}
                    />
                  )}
                  <IconAction
                    icon={Pencil}
                    label={p.edit}
                    tip={ru.paymentIcons.editTip}
                    onClick={() => onEdit(i)}
                  />
                  <IconAction
                    icon={Trash2}
                    variant="danger"
                    label={p.delete}
                    tip={ru.paymentIcons.deleteTip}
                    align="end"
                    disabled={remove.isPending}
                    onClick={async () =>
                      (await confirmed(p.deleteIncomeConfirm(i.name))) && remove.mutate(i.id)
                    }
                  />
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <Missing action={t.addIncome} onAction={() => onEdit("new")}>
          {t.empty}
        </Missing>
      )}
      <FormError error={decide.error || remove.error} />
      <ReceiptsDialog
        key={receiving ?? "none"}
        source={incomes.find((i) => i.id === receiving) ?? null}
        onClose={() => setReceiving(null)}
        notify={notify}
      />
    </Panel>
  );
}
