import { useState } from "react";
import { amountLabel } from "@/shared/lib/plan-currency";
import { useQuery } from "@tanstack/react-query";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { RuleEditor } from "./RuleEditor";
import { ruleStateFrom, type RuleState } from "./rule-state";
import { api, q } from "@/shared/api/client";
import type { Currency, Obligation, ObligationIn, PlannedIn } from "@/shared/api/types";
import { DialogActions } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import { todayIn } from "@/shared/lib/safe-to-spend";
import { moneyIn } from "@/shared/model/model";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput, MonthInput } from "@/shared/ui/date-input";
import { amountsOf, seasonOf } from "@/shared/lib/season";
import { SeasonAmounts } from "./SeasonFields";
import { Select } from "@/shared/ui/select";
import { NumberInput } from "@/shared/ui/number-input";
import {
  OB_KINDS,
  num,
  str,
  applyRule,
  FormError,
  Shell,
  suggestedCategory,
  CategorySelect,
  CurrencySelect,
} from "./fields";

const c = ru.crud;

/** A regular monthly payment, or (on create) a one-off / yearly mandatory item stored as a planned item. */
export function ObligationDialog(props: Parameters<typeof ObligationDialogBody>[0]) {
  // the form state (kind, parts, rule) belongs to one opening: mounting it afresh each time keeps a new payment empty
  return props.value ? (
    <ObligationDialogBody key={props.value === "new" ? "new" : props.value.id} {...props} />
  ) : null;
}

function ObligationDialogBody({
  value,
  onClose,
  notify,
}: {
  value: Obligation | "new" | null;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const p = c.payments;
  const current = value && value !== "new" ? value : null;
  const [period, setPeriod] = useState<"monthly" | "once" | "yearly">("monthly");
  const [rule, setRule] = useState<RuleState>(() => ruleStateFrom(current?.rule));
  const usual = current?.stepAmount ?? current?.amount;
  const [amount, setAmount] = useState(usual == null ? "" : String(usual));
  const [season, setSeason] = useState<string[] | null>(() =>
    current?.season ? amountsOf(current.season, usual ?? 0) : null,
  );
  const [kind, setKind] = useState<Obligation["kind"]>(current?.kind ?? "rent");
  const loan = kind === "credit" || kind === "installment";
  const debt = loan || kind === "private"; // what is left to give back is known
  const [currency, setCurrency] = useState<Currency>(current?.currency ?? "KZT");
  const step = currency === "KZT" ? 1 : ("any" as const);
  const [parts, setParts] = useState<{ name: string; amount: string }[]>(() =>
    (current?.subItems ?? []).map((i) => ({ name: i.name, amount: String(i.amount) })),
  );
  const cats = useQuery(q.categories);
  const obs = useQuery(q.obligations);
  const pls = useQuery(q.planned);
  const save = useWrite(
    async (f: FormData): Promise<unknown> => {
      if (!rule.on && current?.rule && !(await confirmed(ru.rules.removeConfirm)))
        throw new Error(ru.common.cancel);
      const category = str(f.get("category")) || null;
      if (!current && period !== "monthly") {
        const item: PlannedIn = {
          name: str(f.get("name")),
          direction: "expense",
          amount: Number(f.get("amount")),
          currency,
          dueOn: str(f.get("dueOn")),
          repeat: period,
          mandatory: true,
          movable: false,
          category,
        };
        const created = await api.addPlanned(item);
        await applyRule("planned", created.id, rule, false);
        return created;
      }
      const items =
        kind === "utility"
          ? parts
              .filter((i) => i.name.trim() && Number(i.amount) > 0)
              .map((i) => ({ name: i.name.trim(), amount: Number(i.amount) }))
          : [];
      const o: ObligationIn = {
        name: str(f.get("name")),
        kind,
        amount: items.length ? items.reduce((a, i) => a + i.amount, 0) : Number(f.get("amount")),
        subItems: items,
        dayOfMonth: Number(f.get("day")),
        payUntil: num(f.get("payUntil")),
        currency,
        startsAt: str(f.get("startsAt")) || null,
        endsAt: str(f.get("endsAt")) || null,
        category,
        debtLeft: debt ? num(f.get("debtLeft")) : null,
        // the day the debt was true: sent only when typed, a changed debt without it is true today (services/loans)
        ...(debt && str(f.get("debtLeftOn")) ? { debtLeftOn: str(f.get("debtLeftOn")) } : {}),
        principal: kind === "credit" || kind === "installment" ? num(f.get("principal")) : null,
        interestRate: kind === "credit" ? num(f.get("interestRate")) : null,
        lateFee: kind === "credit" || kind === "installment" ? num(f.get("lateFee")) : null,
        limitLevel: kind === "private" ? null : num(f.get("limitLevel")),
        lateRateDay: kind === "credit" || kind === "installment" ? num(f.get("lateRateDay")) : null,
      };
      if (kind !== "savings" && kind !== "private" && !loan) {
        const base = items.length || !current || rule.on ? o.amount : (usual ?? 0);
        o.season = season ? seasonOf(season, base) : null;
        if (o.season?.some((m) => m > 5)) throw new Error(ru.season.tooBig);
      }
      // the amount of a saved payment is changed from a month ("Изменить сумму"); here only a rule sets its fallback
      const { amount: typed, ...rest } = o;
      const saved = current
        ? await api.updateObligation(
            current.id,
            f.get("amount") === null ? rest : { ...rest, amount: typed },
          )
        : await api.addObligation(o);
      await applyRule("obligation", saved.id, rule, !!current?.rule);
      return saved;
    },
    () => {
      onClose();
      notify(c.saved);
    },
  );
  const monthly = !!current || period === "monthly";
  const total = parts.reduce((a, i) => a + (Number(i.amount) > 0 ? Number(i.amount) : 0), 0);
  return (
    <Shell
      open={!!value}
      title={current ? p.editObligation : p.add}
      hint={p.dayHint}
      onClose={onClose}
    >
      <form
        className="nav-form"
        key={current?.id ?? "new"}
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        {!current && (
          <label className="nav-field">
            {p.periodicity}
            <Select value={period} onChange={(e) => setPeriod(e.target.value as typeof period)}>
              <option value="monthly">{p.monthly}</option>
              <option value="once">{p.once}</option>
              <option value="yearly">{p.yearly}</option>
            </Select>
          </label>
        )}
        <label className="nav-field">
          {p.name}
          <input name="name" required maxLength={200} defaultValue={current?.name ?? ""} />
        </label>
        {monthly && kind === "utility" && (
          <fieldset className="nav-field">
            <legend>{p.subItems}</legend>
            {parts.map((it, i) => (
              <div className="nav-actions" key={i}>
                <input
                  aria-label={p.subItemName}
                  placeholder={p.subItemName}
                  maxLength={120}
                  value={it.name}
                  onChange={(e) =>
                    setParts(parts.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))
                  }
                />
                <MoneyInput
                  aria-label={amountLabel(p.subItemAmount, currency)}
                  placeholder={amountLabel(p.subItemAmount, currency)}
                  min={1}
                  step={step}
                  value={it.amount}
                  onValueChange={(v) =>
                    setParts(parts.map((x, j) => (j === i ? { ...x, amount: v } : x)))
                  }
                />
                <button
                  type="button"
                  className="nav-text-button"
                  onClick={() => setParts(parts.filter((_, j) => j !== i))}
                >
                  {p.removeSubItem}
                </button>
              </div>
            ))}
            <button
              type="button"
              className="nav-secondary"
              onClick={() => setParts([...parts, { name: "", amount: "" }])}
            >
              {p.addSubItem}
            </button>
            {total > 0 && <p className="nav-small">{p.subItemsTotal(moneyIn(total, currency))}</p>}
          </fieldset>
        )}
        {kind === "utility" && total > 0 && monthly ? null : current && !rule.on ? (
          <p className="nav-small">{ru.obChange.editAmountHint}</p>
        ) : (
          <label className="nav-field">
            {amountLabel(rule.on ? ru.rules.fallback : c.tx.amount, currency)}
            <MoneyInput
              name="amount"

              min={1}
              step={step}
              required
              value={amount}
              onValueChange={setAmount}
            />
          </label>
        )}
        <CurrencySelect value={currency} onChange={setCurrency} />
        {monthly ? (
          <>
            <label className="nav-field">
              {p.kind}
              <Select
                name="kind"
                value={kind}
                onChange={(e) => setKind(e.target.value as Obligation["kind"])}
              >
                {/* a top-up of savings comes only from a deposit's statement: it is tied to that account */}
                {OB_KINDS.filter((k) => k !== "savings" || kind === "savings").map((k) => (
                  <option key={k} value={k}>
                    {ru.obligationKind[k]}
                  </option>
                ))}
              </Select>
            </label>
            <label className="nav-field">
              {p.day}
              <NumberInput
                name="day"
                min={1}
                max={31}
                required
                defaultValue={current?.dayOfMonth ?? ""}
              />
            </label>
            <label className="nav-field">
              {p.payUntil}
              <NumberInput
                name="payUntil"
                min={1}
                max={31}
                defaultValue={current?.payUntil ?? ""}
              />
            </label>
            <p className="nav-small">{p.payUntilHint}</p>
            <label className="nav-field">
              {ru.obChange.startsAt}
              <MonthInput
                name="startsAt"
                defaultValue={current ? (current.startsAt ?? "") : todayIn().slice(0, 7)}
              />
            </label>
            <label className="nav-field">
              {p.endsAt}
              <MonthInput name="endsAt" defaultValue={current?.endsAt ?? ""} />
            </label>
            {kind !== "savings" && kind !== "private" && !loan && (
              <SeasonAmounts
                value={season}
                base={total > 0 && kind === "utility" ? total : Number(amount) || 0}
                onChange={setSeason}
              />
            )}
            {kind === "private" && <p className="nav-small">{p.privateHint}</p>}
            {debt && (
              <label className="nav-field">
                {amountLabel(p.debtLeft, currency)}
                <MoneyInput
                  name="debtLeft"

                  min={0}
                  step={step}
                  defaultValue={current?.debtLeft ?? ""}
                />
              </label>
            )}
            {debt && (
              <label className="nav-field">
                {p.debtLeftOn}
                <DateInput name="debtLeftOn" max={todayIn()} />
                {current?.debtLeftOn && (
                  <span className="nav-small">
                    {kind === "private"
                      ? formatDay(current.debtLeftOn)
                      : p.debtLeftOnNow(current.debtLeftOn)}
                  </span>
                )}
              </label>
            )}
            {(kind === "credit" || kind === "installment") && (
              <label className="nav-field">
                {amountLabel(p.principal, currency)}
                <MoneyInput
                  name="principal"
                  min={0}
                  step={step}
                  defaultValue={current?.principal ?? ""}
                />
              </label>
            )}
            {(kind === "credit" || kind === "installment") && (
              <>
                <label className="nav-field">
                  {amountLabel(p.lateFee, currency)}
                  <MoneyInput
                    name="lateFee"
                    min={0}
                    step={step}
                    defaultValue={current?.lateFee ?? ""}
                  />
                </label>
                <label className="nav-field">
                  {p.lateRateDay}
                  <NumberInput
                    name="lateRateDay"
                    min={0}
                    max={100}
                    step="any"
                    defaultValue={current?.lateRateDay ?? ""}
                  />
                </label>
              </>
            )}
            {kind === "credit" && (
              <label className="nav-field">
                {p.interestRate}
                <NumberInput
                  name="interestRate"
                  min={0}
                  max={300}
                  step="any"
                  defaultValue={current?.interestRate ?? ""}
                />
              </label>
            )}
            {kind !== "private" && kind !== "savings" && (
              <label className="nav-field">
                {p.limitLevel}
                <Select name="limitLevel" defaultValue={String(current?.limitLevel ?? "")}>
                  {["", "1", "2", "3", "4", "5"].map((k) => (
                    <option key={k} value={k}>
                      {p.limitLevels[k]}
                    </option>
                  ))}
                </Select>
              </label>
            )}
          </>
        ) : (
          <label className="nav-field">
            {p.dueOn}
            <DateInput name="dueOn" required />
          </label>
        )}
        <CategorySelect
          value={current?.categoryId}
          suggested={suggestedCategory(kind, cats.data ?? [])}
        />
        <RuleEditor
          value={rule}
          onChange={setRule}
          self={current ? `ob_${current.id}` : undefined}
          obligations={obs.data}
          planned={pls.data}
        />
        <DialogActions>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <FormError error={save.error} />
        </DialogActions>
      </form>
    </Shell>
  );
}
