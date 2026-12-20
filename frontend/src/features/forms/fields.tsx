import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { useWrite } from "@/shared/ui/hooks";
import { type RuleState } from "./rule-state";
import { api, q, type ApiError } from "@/shared/api/client";
import type { Account, Currency, Obligation, TxKind } from "@/shared/api/types";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { accountLabel } from "@/entities/account";
import { Select } from "@/shared/ui/select";

const c = ru.crud;

export const KINDS = Object.keys(ru.txKind) as TxKind[];

export const OB_KINDS = Object.keys(ru.obligationKind) as Obligation["kind"][];

export const num = (v: FormDataEntryValue | null) =>
  v === null || String(v).trim() === "" ? null : Number(v);

export const str = (v: FormDataEntryValue | null) => (v === null ? "" : String(v).trim());

/** After the item is saved: store its rule, or remove the rule it had when the user switched to a fixed amount. */
export async function applyRule(
  type: "obligation" | "planned",
  id: string,
  state: RuleState,
  had: boolean,
) {
  if (state.on) await api.setRule(type, id, state.rule);
  else if (had) await api.deleteAmountRule(type, id);
}

export function FormError({ error }: { error: Error | null | undefined | string }) {
  if (!error) return null;
  const debug = typeof error === "string" ? undefined : (error as ApiError).debug;
  return (
    <>
      <p className="nav-error" role="alert">
        {typeof error === "string" ? error : `${error.message}. ${c.networkKeep}`}
      </p>
      {debug && (
        <details className="nav-small">
          <summary>
            {debug.type} · {debug.route ?? ""} · #{debug.id}
          </summary>
          {debug.message && <p className="adm-mono">{debug.message}</p>}
          {debug.stack && <pre className="adm-mono nav-stack">{debug.stack}</pre>}
        </details>
      )}
    </>
  );
}

export function Shell({
  open,
  title,
  hint,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  hint?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        className="navigator nav-dialog"
        {...(hint ? {} : { "aria-describedby": undefined })}
      >
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {hint && <DialogDescription>{hint}</DialogDescription>}
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}

const NEW_CATEGORY = "__new";

/** Choosing a category; a missing one can be created right here. Hidden ones are not offered. */
/** The category a payment kind points to: the user's category with that name, else the built-in housing one. */
export function suggestedCategory(kind: string, cats: { id: string; name: string }[]): string {
  const want =
    kind === "rent"
      ? ["жильё", "жилье", "аренда"]
      : kind === "utility"
        ? ["жку", "коммунальные услуги"]
        : null;
  if (!want) return "";
  const hit = cats.find((x) => want.includes(x.name.trim().toLowerCase()));
  return hit?.id ?? (cats.some((x) => x.id === "housing") ? "housing" : "");
}

export function CategorySelect({
  value,
  name = "category",
  suggested,
}: {
  value?: string | null;
  name?: string;
  /** Picked for the user until they choose themselves. */
  suggested?: string;
}) {
  const cats = useQuery(q.categories);
  const [picked, setPicked] = useState(value ?? "");
  const [touched, setTouched] = useState(!!value);
  useEffect(() => {
    if (!touched && suggested !== undefined) setPicked(suggested);
  }, [suggested, touched]);
  const [fresh, setFresh] = useState("");
  const add = useWrite(
    (n: string) => api.addCategory(n),
    (made) => {
      setFresh("");
      setTouched(true);
      setPicked(made.id);
    },
  );
  const create = () => {
    if (fresh.trim()) add.mutate(fresh.trim());
  };
  const creating = picked === NEW_CATEGORY;
  return (
    <>
      <label className="nav-field">
        {c.tx.category}
        <Select
          value={picked}
          onChange={(e) => {
            setTouched(true);
            setPicked(e.target.value);
          }}
        >
          <option value="">—</option>
          {(cats.data ?? [])
            .filter((x) => !x.hidden || x.id === value)
            .map((x) => (
              <option key={x.id} value={x.id}>
                {x.name}
              </option>
            ))}
          <option value={NEW_CATEGORY}>{ru.cats.createOption}</option>
        </Select>
      </label>
      <input type="hidden" name={name} value={creating ? "" : picked} />
      {creating && (
        <>
          <label className="nav-field">
            {ru.cats.newName}
            <input
              value={fresh}
              maxLength={80}
              autoFocus
              onChange={(e) => setFresh(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter") return;
                e.preventDefault(); // the outer form is not sent
                create();
              }}
            />
          </label>
          <button
            type="button"
            className="nav-secondary"
            disabled={add.isPending || !fresh.trim()}
            onClick={create}
          >
            {ru.cats.create}
          </button>
          <FormError error={add.error} />
        </>
      )}
    </>
  );
}

export function AccountSelect({
  accounts,
  value,
  optional = false,
  label = c.tx.account,
  name = "account",
}: {
  name?: string;
  label?: string;
  accounts: Account[];
  value?: string | null;
  optional?: boolean;
}) {
  return (
    <label className="nav-field">
      {label}
      <Select
        name={name}
        defaultValue={value ?? (optional ? "" : accounts[0]?.id)}
        required={!optional}
      >
        {optional && <option value="">{c.payments.noAccount}</option>}
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>
            {accountLabel(a)}
          </option>
        ))}
      </Select>
    </label>
  );
}

export function diff(a: Record<string, unknown>, b: Record<string, unknown>) {
  return Object.keys(b)
    .filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k]))
    .map((k) => `${k}: ${a[k] ?? "—"} → ${b[k] ?? "—"}`)
    .join(", ");
}

export function CurrencySelect({
  value,
  onChange,
}: {
  value: Currency;
  onChange: (c: Currency) => void;
}) {
  return (
    <label className="nav-field">
      {ru.scenarios.currency}
      <Select name="currency" value={value} onChange={(e) => onChange(e.target.value as Currency)}>
        {(["KZT", "USD", "EUR", "RUB"] as const).map((code) => (
          <option key={code} value={code}>
            {ru.scenarios.currencyName[code]}
          </option>
        ))}
      </Select>
    </label>
  );
}
