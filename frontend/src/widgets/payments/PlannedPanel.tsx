import { useState } from "react";
import { Pencil, Plus, Trash2, Undo2, Ban } from "lucide-react";
import { api } from "@/shared/api/client";
import type { Account, PlannedPayment } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { anchorId, objectAnchor } from "@/shared/lib/nav-target";
import { formatDay } from "@/shared/lib/navigator-live";
import { moneyIn } from "@/shared/model/model";
import { DayButton } from "@/entities/day";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { PlannedDialog, SettleDialog, FormError } from "@/features/forms";
import { YearlyPresets } from "@/features/plan-edit";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { IconAction } from "@/shared/ui/IconAction";
import { RuleLine } from "@/features/forms";
import { InTenge } from "./decision";

const p = ru.crud.payments;

/** One-off and yearly planned items with partial payment. */
export function PlannedPanel({
  planned,
  accounts,
  today,
  notify,
}: {
  planned: PlannedPayment[];
  accounts: Account[];
  today: string;
  notify: (m: string) => void;
}) {
  const [editing, setEditing] = useState<PlannedPayment | "new" | null>(null),
    [paying, setPaying] = useState<PlannedPayment | null>(null);
  const update = useWrite(
    ({ id, cancelled }: { id: string; cancelled: boolean }) => api.updatePlanned(id, { cancelled }),
    () => notify(ru.crud.saved),
  );
  const remove = useWrite(
    (id: string) => api.deletePlanned(id),
    () => notify(ru.crud.deleted),
  );
  return (
    <Panel
      anchor="planned"
      title={p.plannedTitle}
      action={
        <button className="nav-primary" onClick={() => setEditing("new")}>
          <Plus size={16} /> {p.addPlanned}
        </button>
      }
    >
      {planned.length ? (
        <div className="nav-live-list">
          {planned.map((x) => {
            const overdue = x.status !== "cancelled" && x.left > 0 && (x.dueTo ?? x.dueOn) < today;
            return (
              <div
                className="nav-live-row nav-row-split"
                key={x.id}
                id={anchorId(objectAnchor("planned", x.id))}
              >
                <div>
                  <strong>{x.name}</strong>{" "}
                  <span
                    className={`nav-pill ${x.status === "paid" ? "ok" : x.status === "cancelled" ? "off" : "warn"}`}
                  >
                    {p.status[x.status]}
                  </span>
                  <p className="nav-small">
                    <DayButton date={x.dueOn}>{formatDay(x.dueOn)}</DayButton>
                    {x.dueTo ? ` – ${formatDay(x.dueTo)}` : ""} ·{" "}
                    {x.repeat === "yearly" ? p.yearly : p.once}
                    {x.mandatory ? ` · ${p.mandatory.toLowerCase()}` : ""}
                    {x.movable ? ` · ${p.movable.toLowerCase()}` : ""}
                    {x.status === "partial" ? ` · ${p.left(moneyIn(x.left, x.currency))}` : ""}
                  </p>
                  <RuleLine rule={x.rule} />
                  {overdue && <p className="nav-small nav-danger">{p.overdue}</p>}
                </div>
                <strong className={x.direction === "income" ? "nav-positive" : ""}>
                  {x.direction === "income" ? "+" : "−"}
                  {moneyIn(x.amount, x.currency)}
                  <InTenge item={x} amount={x.amount} />
                </strong>
                <div className="nav-actions">
                  {x.status !== "paid" && x.status !== "cancelled" && (
                    <button className="nav-primary" onClick={() => setPaying(x)}>
                      {p.pay}
                    </button>
                  )}
                  <IconAction
                    icon={Pencil}
                    label={p.edit}
                    tip={ru.paymentIcons.editTip}
                    onClick={() => setEditing(x)}
                  />
                  {x.status !== "paid" && (
                    <IconAction
                      icon={x.status === "cancelled" ? Undo2 : Ban}
                      label={x.status === "cancelled" ? p.uncancel : p.cancel}
                      tip={
                        x.status === "cancelled"
                          ? ru.paymentIcons.uncancelTip
                          : ru.paymentIcons.cancelTip
                      }
                      disabled={update.isPending}
                      onClick={() =>
                        update.mutate({ id: x.id, cancelled: x.status !== "cancelled" })
                      }
                    />
                  )}
                  <IconAction
                    icon={Trash2}
                    variant="danger"
                    label={p.delete}
                    tip={ru.paymentIcons.deleteTip}
                    align="end"
                    disabled={remove.isPending}
                    onClick={async () =>
                      (await confirmed(p.deletePlannedConfirm(x.name))) && remove.mutate(x.id)
                    }
                  />
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <Missing action={p.addPlanned} onAction={() => setEditing("new")}>
          {p.emptyPlanned}
        </Missing>
      )}
      <FormError error={update.error || remove.error} />
      <YearlyPresets planned={planned} notify={notify} />
      <PlannedDialog
        value={editing}
        accounts={accounts}
        onClose={() => setEditing(null)}
        notify={notify}
      />
      <SettleDialog
        item={paying}
        accounts={accounts}
        today={today}
        onClose={() => setPaying(null)}
        notify={notify}
      />
    </Panel>
  );
}
