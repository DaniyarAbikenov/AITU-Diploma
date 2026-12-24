import { useState } from "react";
import { amountLabel } from "@/shared/lib/plan-currency";
import { useQuery } from "@tanstack/react-query";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { RuleEditor } from "./RuleEditor";
import { ruleStateFrom, type RuleState } from "./rule-state";
import { api, q } from "@/shared/api/client";
import type { Account, Currency, PlannedIn, PlannedPayment } from "@/shared/api/types";
import { DialogActions } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";
import {
  str,
  applyRule,
  FormError,
  Shell,
  CategorySelect,
  AccountSelect,
  CurrencySelect,
} from "./fields";

const c = ru.crud;

export function PlannedDialog({
  value,
  accounts,
  onClose,
  notify,
}: {
  value: PlannedPayment | "new" | null;
  accounts: Account[];
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const p = c.payments;
  const current = value && value !== "new" ? value : null;
  const [error, setError] = useState("");
  const [rule, setRule] = useState<RuleState>(() => ruleStateFrom(current?.rule));
  const [picked, setCurrency] = useState<Currency | null>(null);
  const [direction, setDirection] = useState<PlannedIn["direction"] | null>(null);
  const income = (direction ?? current?.direction ?? "expense") === "income";
  const currency = picked ?? current?.currency ?? "KZT";
  const close = () => {
    setCurrency(null);
    setDirection(null);
    onClose();
  };
  const obs = useQuery(q.obligations);
  const pls = useQuery(q.planned);
  const save = useWrite(
    async (item: PlannedIn) => {
      if (!rule.on && current?.rule && !(await confirmed(ru.rules.removeConfirm)))
        throw new Error(ru.common.cancel);
      const saved = current
        ? await api.updatePlanned(current.id, item)
        : await api.addPlanned(item);
      await applyRule("planned", saved.id, rule, !!current?.rule);
      return saved;
    },
    () => {
      close();
      notify(c.saved);
    },
  );
  return (
    <Shell
      open={!!value}
      title={current ? p.editPlanned : p.addPlanned}
      hint={p.plannedHint}
      onClose={close}
    >
      <form
        className="nav-form"
        key={current?.id ?? "new"}
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const item: PlannedIn = {
            name: str(f.get("name")),
            direction: str(f.get("direction")) as PlannedIn["direction"],
            amount: Number(f.get("amount")),
            currency,
            dueOn: str(f.get("dueOn")),
            dueTo: str(f.get("dueTo")) || null,
            repeat: str(f.get("repeat")) as PlannedIn["repeat"],
            accountId: str(f.get("account")) || null,
            ...(income
              ? { minimum: Number(f.get("minimum")) || 0 }
              : {
                  category: str(f.get("category")) || null,
                  mandatory: f.get("mandatory") === "on",
                  movable: f.get("movable") === "on",
                  reservedAccountId: str(f.get("reservedAccount")) || null,
                  reserved: str(f.get("reserved")) ? Number(f.get("reserved")) : null,
                }),
          };
          if (income && (item.minimum ?? 0) > item.amount) return setError(p.minimumTooBig);
          if (item.dueTo && item.dueTo < item.dueOn)
            return setError("Конец интервала раньше начала.");
          setError("");
          save.mutate(item);
        }}
      >
        <label className="nav-field">
          {p.name}
          <input name="name" required maxLength={200} defaultValue={current?.name ?? ""} />
        </label>
        <label className="nav-field">
          {p.direction}
          <Select
            name="direction"
            defaultValue={current?.direction ?? "expense"}
            onChange={(e) => setDirection(e.target.value as PlannedIn["direction"])}
          >
            <option value="expense">{c.tx.expense}</option>
            <option value="income">{c.tx.income}</option>
          </Select>
        </label>
        <label className="nav-field">
          {amountLabel(rule.on ? ru.rules.fallback : c.tx.amount, currency)}
          <MoneyInput
            name="amount"

            min={1}
            step={currency === "KZT" ? 1 : "any"}
            required
            defaultValue={current?.baseAmount ?? current?.amount ?? ""}
          />
        </label>
        <CurrencySelect value={currency} onChange={setCurrency} />
        <label className="nav-field">
          {p.dueOn}
          <DateInput name="dueOn" required defaultValue={current?.dueOn ?? ""} />
        </label>
        <label className="nav-field">
          {p.dueTo}
          <DateInput name="dueTo" defaultValue={current?.dueTo ?? ""} />
        </label>
        <label className="nav-field">
          {p.periodicity}
          <Select name="repeat" defaultValue={current?.repeat ?? "once"}>
            <option value="once">{p.once}</option>
            <option value="yearly">{p.yearly}</option>
          </Select>
        </label>
        {income && (
          <>
            <label className="nav-field">
              {p.minimum}
              <MoneyInput
                name="minimum"
                min={0}
                step={currency === "KZT" ? 1 : "any"}
                defaultValue={current?.minimum ?? 0}
              />
            </label>
            <p className="nav-small">{p.minimumHint}</p>
          </>
        )}
        {!income && <CategorySelect value={current?.categoryId} />}
        <AccountSelect accounts={accounts} value={current?.accountId ?? ""} optional />
        <RuleEditor
          value={rule}
          onChange={setRule}
          self={current ? `pl_${current.id}` : undefined}
          obligations={obs.data}
          planned={pls.data}
        />
        {!income && (
          <>
            <AccountSelect
              accounts={accounts.filter((a) => a.kind === "savings" || a.kind === "deposit")}
              name="reservedAccount"
              label={p.reservedAccount}
              value={current?.reservedAccountId ?? ""}
              optional
            />
            <label className="nav-field">
              {p.reserved}
              <MoneyInput name="reserved" min={1} defaultValue={current?.reserved ?? ""} />
            </label>
            <p className="nav-small">{p.reservedHint}</p>
            <label className="nav-checkbox">
              <input type="checkbox" name="mandatory" defaultChecked={current?.mandatory ?? true} />
              {p.mandatory}
            </label>
            <label className="nav-checkbox">
              <input type="checkbox" name="movable" defaultChecked={current?.movable ?? false} />
              {p.movable}
            </label>
          </>
        )}
        <DialogActions>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <FormError error={error || save.error} />
        </DialogActions>
      </form>
    </Shell>
  );
}
