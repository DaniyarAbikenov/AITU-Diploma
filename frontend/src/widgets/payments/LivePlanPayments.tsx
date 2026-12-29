import { EndField, OffMonthsField } from "@/features/forms";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { Currency, IncomeIn, IncomeKind, IncomeSource } from "@/shared/api/types";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogActions,
} from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { amountLabel } from "@/shared/lib/plan-currency";
import { PlanBasisPanel } from "@/features/plan-edit";
import { NeedsPanel, PayoutRulesPanel } from "@/widgets/money-plan";
import { IncomesPanel } from "./IncomesPanel";
import { ObligationsPanel } from "./ObligationsPanel";
import { PlannedPanel } from "./PlannedPanel";
import { MonthOutlook } from "./MonthOutlook";
import { monthAt } from "@/shared/lib/plan-shares";
import { CandidatesPanel } from "./CandidatesPanel";
import { DebtLoad } from "./DebtLoad";
import { LiveLoans } from "./LiveLoans";
import type { LiveProps } from "@/shared/model/types";
import { MoneyInput } from "@/shared/ui/money-input";
import { Select } from "@/shared/ui/select";
import { NumberInput } from "@/shared/ui/number-input";

const t = ru.live.calendar;

/** "Payments and incomes": the one place where what the plan is made of is added and changed; loans and instalments
 * with their debt and the debt load live here too (they were a view of their own, «Долги»). */
export function LivePlanPayments(props: LiveProps) {
  const { obligations, incomes, planned, accounts, today, notify, go } = props;
  const [editing, setEditing] = useState<IncomeSource | "new" | null>(null);
  // one month for the whole screen: the summary, the chart and the lists below follow it
  const [offset, setOffset] = useState(0);
  const month = monthAt(today, offset);
  return (
    <>
      <MonthOutlook {...props} offset={offset} setOffset={setOffset} />
      <IncomesPanel incomes={incomes} onEdit={setEditing} notify={notify} month={month} />
      <ObligationsPanel obligations={obligations} notify={notify} month={month} />
      <CandidatesPanel notify={notify} />
      {obligations.some(
        (o) => !o.rejected && (o.kind === "credit" || o.kind === "installment"),
      ) && (
        <>
          <LiveLoans notify={notify} />
          <DebtLoad notify={notify} />
        </>
      )}
      <PlanBasisPanel today={today} notify={notify} go={go} />
      <NeedsPanel obligations={obligations} notify={notify} />
      <PayoutRulesPanel notify={notify} />
      <PlannedPanel planned={planned} accounts={accounts} today={today} notify={notify} />
      <IncomeDialog
        value={editing}
        onClose={() => setEditing(null)}
        onSaved={() => {
          setEditing(null);
          notify(ru.crud.saved);
        }}
      />
    </>
  );
}

const INCOME_KINDS: IncomeKind[] = ["salary", "family_help", "rental", "alimony", "other"];
const num = (v: FormDataEntryValue | null) => (v === null || v === "" ? null : Number(v));

export function IncomeDialog({
  value,
  onClose,
  onSaved,
}: {
  value: IncomeSource | "new" | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const qc = useQueryClient();
  const current = value && value !== "new" ? value : null;
  const save = useMutation({
    mutationFn: (v: IncomeIn) => (current ? api.updateIncome(current.id, v) : api.addIncome(v)),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["income"] });
      onSaved();
    },
  });
  const [error, setError] = useState("");
  // what the person changed in this opening of the dialog; undefined = as saved
  const [edited, setEdited] = useState<{
    id?: string;
    end?: string | null;
    off?: number[] | null;
    day?: number;
  }>({});
  const mine = edited.id === current?.id ? edited : {};
  const change = (v: Omit<typeof edited, "id">) => setEdited({ ...mine, ...v, id: current?.id });
  const end = mine.end !== undefined ? mine.end : (current?.endsAt ?? null);
  const savedOff = (current?.season ?? []).flatMap((m, i) => (m === 0 ? [i] : []));
  const off = mine.off !== undefined ? mine.off : savedOff.length ? savedOff : null;
  const day = mine.day ?? current?.dayOfMonth ?? 0;
  const [picked, setPicked] = useState<{ id?: string; currency: Currency }>();
  const currency =
    (picked && picked.id === current?.id ? picked.currency : current?.currency) ?? "KZT";
  const step = currency === "KZT" ? 1 : ("any" as const);
  return (
    <Dialog open={!!value} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="navigator nav-dialog">
        <DialogHeader>
          <DialogTitle>{current ? t.editIncome : t.addIncome}</DialogTitle>
          <DialogDescription>{t.incomeHint}</DialogDescription>
        </DialogHeader>
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            const v: IncomeIn = {
              name: String(f.get("name")).trim(),
              dayOfMonth: Number(f.get("day")),
              dayFrom: num(f.get("dayFrom")),
              amount: Number(f.get("amount")),
              amountMin: num(f.get("min")),
              amountMax: num(f.get("max")),
              kind: String(f.get("kind")) as IncomeKind,
              currency: String(f.get("currency")) as Currency,
              endsAt: end || null,
              season: off?.length
                ? Array.from({ length: 12 }, (_, i) =>
                    off.includes(i) ? 0 : current?.season?.[i] || 1,
                  )
                : null,
            };
            if (v.amountMin != null && v.amountMax != null && v.amountMin > v.amountMax) {
              setError("Минимум больше максимума.");
              return;
            }
            setError("");
            save.mutate(v);
          }}
        >
          <label className="nav-field">
            {t.incomeName}
            <input
              name="name"
              required
              maxLength={200}
              defaultValue={current?.name ?? "Зарплата"}
            />
          </label>
          <label className="nav-field">
            {ru.incomeKind.label}
            <Select name="kind" defaultValue={current?.kind ?? "salary"}>
              {INCOME_KINDS.map((k) => (
                <option key={k} value={k}>
                  {ru.incomeKind[k]}
                </option>
              ))}
            </Select>
          </label>
          <p className="nav-small">{ru.incomeKind.familyHint}</p>
          <p className="nav-small">{ru.incomeKind.alimonyHint}</p>
          <label className="nav-field">
            {ru.scenarios.currency}
            <Select
              name="currency"
              value={currency}
              onChange={(e) => setPicked({ id: current?.id, currency: e.target.value as Currency })}
            >
              {(["KZT", "USD", "EUR", "RUB"] as const).map((c) => (
                <option key={c} value={c}>
                  {ru.scenarios.currencyName[c]}
                </option>
              ))}
            </Select>
          </label>
          <label className="nav-field">
            {t.incomeDay}
            <NumberInput
              name="day"
              min={1}
              max={31}
              required
              defaultValue={current?.dayOfMonth}
              onChange={(e) => change({ day: Number(e.target.value) })}
            />
          </label>
          <label className="nav-field">
            {t.incomeDayFrom}
            <NumberInput name="dayFrom" min={1} max={31} defaultValue={current?.dayFrom ?? ""} />
          </label>
          <p className="nav-small">{t.incomeDayFromHint}</p>
          <label className="nav-field">
            {amountLabel(t.incomeAmount, currency)}
            <MoneyInput
              name="amount"

              min={1}
              step={step}
              required
              defaultValue={current?.amount}
            />
          </label>
          <label className="nav-field">
            {amountLabel(t.incomeMin, currency)}
            <MoneyInput
              name="min"

              min={1}
              step={step}
              defaultValue={current?.amountMin ?? ""}
            />
          </label>
          <label className="nav-field">
            {amountLabel(t.incomeMax, currency)}
            <MoneyInput
              name="max"

              min={1}
              step={step}
              defaultValue={current?.amountMax ?? ""}
            />
          </label>
          <EndField value={end} day={day} onChange={(v) => change({ end: v })} />
          <OffMonthsField off={off} onChange={(v) => change({ off: v })} />
          <DialogActions>
            <button className="nav-primary" disabled={save.isPending}>
              {ru.common.save}
            </button>
            {(error || save.isError) && (
              <p className="nav-error" role="alert">
                {error || save.error?.message}
              </p>
            )}
          </DialogActions>
        </form>
      </DialogContent>
    </Dialog>
  );
}
