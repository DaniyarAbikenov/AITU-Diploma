import { useState } from "react";
import { api } from "@/shared/api/client";
import type { Certificate, CertificateContract, CertificateItem } from "@/shared/api/types";
import { NumberInput } from "@/shared/ui/number-input";
import { Select } from "@/shared/ui/select";
import { ru } from "@/shared/i18n/ru";
import {
  certificateItems,
  firstChoices,
  knownDay,
  MAX_TERM,
  TERMS,
  termPayment,
  type Choice,
} from "@/shared/lib/certificate";
import { formatDay } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { FormError } from "@/features/forms";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.cert;

/** A bank's debt certificate next to the app's loans: nothing is saved until the person confirms. */
export function CertificateReview({
  certificate,
  onSaved,
}: {
  certificate: Certificate;
  onSaved: (done: { updated: number; created: number; closed?: number }) => void;
}) {
  const [choices, setChoices] = useState<Choice[]>(() => firstChoices(certificate));
  // loans that are no longer in the certificate: closed only when the person says so
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const set = (i: number, p: Partial<Choice>) =>
    setChoices((list) => list.map((c, n) => (n === i ? { ...c, ...p } : c)));
  const save = useWrite(
    (items: CertificateItem[]) => api.applyCertificate(certificate.issuedOn, items, [...closed]),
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
      {!!certificate.missing?.length && (
        <div
          className="nav-contract"
          role="group"
          aria-label={t.missingTitle(certificate.missing.length)}
        >
          <strong>{t.missingTitle(certificate.missing.length)}</strong>
          <p className="nav-small">{t.missingHint}</p>
          {certificate.missing.map((l) => {
            const on = closed.has(l.id);
            return (
              <div className="nav-live-row" key={l.id}>
                <span>{t.missingRow(l.name, l.debtLeft == null ? null : money(l.debtLeft))}</span>
                <span className="nav-terms">
                  <button
                    type="button"
                    className={on ? "active" : undefined}
                    aria-pressed={on}
                    disabled={save.isPending}
                    onClick={() => setClosed((s) => new Set(s).add(l.id))}
                  >
                    {t.missingClosed}
                  </button>
                  <button
                    type="button"
                    className={!on ? "active" : undefined}
                    aria-pressed={!on}
                    disabled={save.isPending}
                    onClick={() =>
                      setClosed((s) => {
                        const n = new Set(s);
                        n.delete(l.id);
                        return n;
                      })
                    }
                  >
                    {t.missingOpen}
                  </button>
                </span>
              </div>
            );
          })}
          <p className="nav-small">{t.missingNote}</p>
        </div>
      )}
      {problem && <p className="nav-warning">{t.problem[problem]}</p>}
      <div className="nav-actions">
        <button
          type="button"
          className="nav-primary"
          disabled={save.isPending || !!problem || (!items.length && !closed.size)}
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
  const title = c.mask ? `${c.title} ${c.mask}` : c.title;
  const day = knownDay(certificate.loans);
  return (
    <div className="nav-contract" role="group" aria-label={title}>
      <strong>{title}</strong>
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
          <Term contract={c} choice={choice} disabled={disabled} onChange={onChange} />
          <label className="nav-field">
            {t.day}
            <NumberInput
              value={choice.day}
              min={1}
              max={31}
              disabled={disabled}
              onChange={(e) => onChange({ day: e.target.value })}
            />
            {day != null && choice.day === String(day) && (
              <span className="nav-small">
                {certificate.loans.every((l) => l.dayOfMonth === day) ? t.dayKnown : t.dayOneOf}
              </span>
            )}
          </label>
        </>
      )}
    </div>
  );
}

/** The months of a new loan instead of its payment: usual terms or an own number, the payment is counted below. */
function Term({
  contract,
  choice,
  disabled,
  onChange,
}: {
  contract: CertificateContract;
  choice: Choice;
  disabled: boolean;
  onChange: (p: Partial<Choice>) => void;
}) {
  const result = termPayment(contract, choice.term);
  // the label does not depend on the term: any valid one tells whether the whole loan or the debt left is divided
  const label = termPayment(contract, "1")?.whole ? t.term : t.termLeft;
  return (
    <div className="nav-field" role="group" aria-label={label}>
      <span>{label}</span>
      <div className="nav-terms">
        {TERMS.map((n) => {
          const on = !choice.customTerm && choice.term === String(n);
          return (
            <button
              key={n}
              type="button"
              className={on ? "active" : undefined}
              aria-pressed={on}
              disabled={disabled}
              onClick={() => onChange({ term: String(n), customTerm: false })}
            >
              {n}
            </button>
          );
        })}
        <button
          type="button"
          className={choice.customTerm ? "active" : undefined}
          aria-pressed={choice.customTerm}
          disabled={disabled}
          onClick={() => !choice.customTerm && onChange({ term: "", customTerm: true })}
        >
          {t.termOther}
        </button>
      </div>
      {choice.customTerm && (
        <NumberInput
          aria-label={t.termOwn}
          placeholder={t.termOwn}
          value={choice.term}
          min={1}
          max={MAX_TERM}
          disabled={disabled}
          onChange={(e) => onChange({ term: e.target.value })}
        />
      )}
      {result && (
        <span className="nav-small" role="status">
          {t.payment(money(result.payment), money(result.sum), choice.term)}
          {result.whole ? ` ${t.paymentsLeft(result.left)}` : ""}
          {choice.kind === "credit" ? ` ${t.noInterest}` : ""}
        </span>
      )}
    </div>
  );
}
