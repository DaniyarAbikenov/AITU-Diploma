import type { Account, AccountCurrency, AccountKind, Availability } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";
import { NumberInput } from "@/shared/ui/number-input";

export const KINDS = Object.keys(ru.accountKind) as AccountKind[];

export const CURRENCIES: AccountCurrency[] = ["KZT", "USD", "EUR", "RUB"];

/** Empty input = unknown (null), never 0. */
export const opt = (v: FormDataEntryValue | null) =>
  v === null || String(v).trim() === "" ? null : Number(v);

/** Empty fields = not frozen / unknown; an empty blocked amount with a date = the whole balance is frozen. */
export function availabilityFrom(f: FormData): Availability {
  const until = String(f.get("frozenUntil") ?? "").trim();
  return {
    frozenUntil: until || null,
    frozenAmount: until ? opt(f.get("frozenAmount")) : null,
    interestRate: opt(f.get("interestRate")),
    earlyWithdrawal: (String(f.get("earlyWithdrawal") ?? "") ||
      null) as Availability["earlyWithdrawal"],
  };
}

export function AvailabilityFields({ a }: { a?: Account }) {
  return (
    <>
      <label className="nav-field">
        {ru.dep.frozenUntilField}
        <DateInput name="frozenUntil" defaultValue={a?.frozenUntil ?? ""} />
      </label>
      <label className="nav-field">
        {ru.dep.frozenAmountField}
        <MoneyInput
          name="frozenAmount"

          min={0}
          step={0.01}
          defaultValue={
            a?.frozenUntil && a.frozenAmount != null && a.frozenAmount !== a.currentBalance
              ? a.frozenAmount
              : ""
          }
        />
      </label>
      <label className="nav-field">
        {ru.dep.rate}
        <NumberInput
          name="interestRate"
          min={0}
          max={100}
          step={0.01}
          defaultValue={a?.interestRate ?? ""}
        />
      </label>
      <label className="nav-field">
        {ru.dep.earlyField}
        <Select name="earlyWithdrawal" defaultValue={a?.earlyWithdrawal ?? ""}>
          {Object.entries(ru.dep.earlyOptions).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
      </label>
    </>
  );
}
