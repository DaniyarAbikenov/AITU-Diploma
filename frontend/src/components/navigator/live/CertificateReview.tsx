import { useState } from "react";
import { api } from "@/api/client";
import type { Certificate, CertificateContract, CertificateItem } from "@/api/types";
import { MoneyInput } from "@/components/ui/money-input";
import { NumberInput } from "@/components/ui/number-input";
import { Select } from "@/components/ui/select";
import { ru } from "@/i18n/ru";
import { certificateItems, firstChoices, type Choice } from "@/lib/certificate";
import { formatDay } from "@/lib/navigator-live";
import { money } from "../model";
import { FormError } from "./forms";
import { useWrite } from "./hooks";

const t = ru.cert;

/** A bank's debt certificate next to the app's loans: nothing is saved until the person confirms. */
export function CertificateReview({
  certificate,
  onSaved,
}: {
  certificate: Certificate;
  onSaved: (done: { updated: number; created: number }) => void;
}) {
  const [choices, setChoices] = useState<Choice[]>(() => firstChoices(certificate));
  const set = (i: number, p: Partial<Choice>) =>
    setChoices((list) => list.map((c, n) => (n === i ? { ...c, ...p } : c)));
  const save = useWrite(
    (items: CertificateItem[]) => api.applyCertificate(certificate.issuedOn, items),
    onSaved,
  );
  const { items, problem } = certificateItems(certificate, choices);
  return (
    <div>
      <p className="nav-small">{t.intro(formatDay(certificate.issuedOn))}</p>
      {certificate.contracts.map((c, i) => (
        <Contract
          key={`${c.key}-${i}`}
          contract={c}
          certificate={certificate}
          choice={choices[i]}
          disabled={save.isPending}
          onChange={(p) => set(i, p)}
        />
      ))}
      {problem && <p className="nav-warning">{t.problem[problem]}</p>}
      <div className="nav-actions">
        <button
          type="button"
          className="nav-primary"
          disabled={save.isPending || !!problem || !items.length}
          onClick={() => save.mutate(items)}
        >
          {t.save}
        </button>
      </div>
      <p className="nav-small">{t.keeps}</p>
      <FormError error={save.error} />
    </div>
  );
}

function Contract({
  contract: c,
  certificate,
  choice,
  disabled,
  onChange,
}: {
  contract: CertificateContract;
  certificate: Certificate;
  choice: Choice;
  disabled: boolean;
  onChange: (p: Partial<Choice>) => void;
}) {
  const loan = certificate.loans.find((l) => l.id === choice.action);
  const older = !!loan?.debtTypedOn && loan.debtTypedOn > certificate.issuedOn;
  const diff = loan?.debtLeft == null ? null : Math.round((c.debt - loan.debtLeft) * 100) / 100;
  return (
    <fieldset className="nav-note">
      <legend>
        <strong>
          {c.title}
          {c.mask ? ` ${c.mask}` : ""}
        </strong>
      </legend>
      <p className="nav-small">
        {c.closed
          ? t.closed(c.closedOn ? formatDay(c.closedOn) : null)
          : `${t.debt(money(c.debt))} · ${
              c.overdue == null
                ? t.overdueUnknown
                : c.overdue > 0
                  ? t.overdue(money(c.overdue))
                  : t.noOverdue
            }`}
      </p>
      <label className="nav-field">
        {t.action}
        <Select
          value={choice.action}
          disabled={disabled}
          onChange={(e) => onChange({ action: e.target.value })}
        >
          <option value="skip">{t.skip}</option>
          {certificate.loans.map((l) => (
            <option key={l.id} value={l.id}>
              {t.update(l.name)}
            </option>
          ))}
          {!c.closed && <option value="new">{t.create}</option>}
        </Select>
      </label>
      {loan && (
        <p className={diff ? "nav-warning" : "nav-small"}>
          {loan.debtLeft == null
            ? t.appUnknown
            : diff
              ? t.differs(money(loan.debtLeft), money(c.debt), money(Math.abs(diff)), diff > 0)
              : t.same}
        </p>
      )}
      {older && <p className="nav-warning">{t.older(formatDay(loan.debtTypedOn!))}</p>}
      {choice.action === "new" && (
        <>
          <p className="nav-small">{t.newHint}</p>
          <label className="nav-field">
            {t.name}
            <input
              value={choice.name}
              maxLength={200}
              disabled={disabled}
              onChange={(e) => onChange({ name: e.target.value })}
            />
          </label>
          <label className="nav-field">
            {t.kind}
            <Select
              value={choice.kind}
              disabled={disabled}
              onChange={(e) => onChange({ kind: e.target.value as Choice["kind"] })}
            >
              <option value="installment">{ru.debts.loanKind.installment}</option>
              <option value="credit">{ru.debts.loanKind.credit}</option>
            </Select>
          </label>
          <label className="nav-field">
            {t.payment}
            <MoneyInput
              value={choice.payment}
              min={1}
              disabled={disabled}
              onValueChange={(v) => onChange({ payment: v })}
            />
          </label>
          <label className="nav-field">
            {t.day}
            <NumberInput
              value={choice.day}
              min={1}
              max={31}
              disabled={disabled}
              onChange={(e) => onChange({ day: e.target.value })}
            />
          </label>
        </>
      )}
    </fieldset>
  );
}
