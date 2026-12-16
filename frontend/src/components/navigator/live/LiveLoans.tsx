import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/api/client";
import type { Loan, UnassignedLoanPayment } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatDay, formatMonth } from "@/lib/navigator-live";
import { money } from "../model";
import { DayButton } from "../screens/DayButton";
import { Panel } from "../shared";
import { Missing } from "./common";
import { FormError } from "./forms";
import { useWrite } from "./hooks";
import { Select } from "@/components/ui/select";

const t = ru.debts;

/** One loan: every figure comes from GET /loans (services/loans), the screen only shows it. */
function LoanCard({ loan }: { loan: Loan }) {
  return (
    <div className="nav-live-row" style={{ display: "block" }}>
      <div>
        <strong>{loan.name}</strong>{" "}
        <span className="nav-small">{t.loanPayment(money(loan.payment), loan.dayOfMonth)}</span>
      </div>
      {loan.debtLeft != null ? (
        <>
          <p className="nav-large">
            {t.loanLeft} {money(loan.debtLeft)}
            {loan.debtEstimated && <span className="nav-small"> · {t.loanLeftEstimated}</span>}
          </p>
          <p className="nav-small">
            {loan.debtTyped != null && loan.debtTypedOn
              ? t.loanTyped(money(loan.debtTyped), formatDay(loan.debtTypedOn))
              : ""}
            {" · "}
            {t.loanSince(money(loan.plannedPaid), money(loan.extraPaid))}
            {loan.closesAt
              ? ` · ${t.loanCloses(formatMonth(loan.closesAt))}`
              : loan.debtLeft > 0
                ? ` · ${t.loanClosesNever}`
                : ""}
          </p>
        </>
      ) : (
        <p className="nav-small">{t.loanLeftUnknown}</p>
      )}
      <p className="nav-small">
        {loan.principal != null ? t.loanPrincipal(money(loan.principal)) : ""}
        {loan.principal != null && loan.extraThisMonth > 0 ? " · " : ""}
        {loan.extraThisMonth > 0 ? t.loanExtraMonth(money(loan.extraThisMonth)) : ""}
      </p>
      {loan.payments.length > 0 && (
        <details className="nav-small">
          <summary>{t.loanPaymentsTitle(loan.payments.length)}</summary>
          {loan.payments.map((p) => (
            <div className="nav-live-row" key={p.transactionId}>
              <div>
                <DayButton date={p.date}>{formatDay(p.date)}</DayButton> · {p.merchant}
                <div className="nav-small">{t.loanPart(money(p.planned), money(p.extra))}</div>
              </div>
              <strong>{money(p.paid)}</strong>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}

/** Payments whose name fits several loans and whose amount matches none: the user picks the loan once. */
function Unassigned({
  items,
  loans,
  notify,
}: {
  items: UnassignedLoanPayment[];
  loans: Loan[];
  notify: (m: string) => void;
}) {
  const pick = useWrite(
    ({ loan, tx }: { loan: string; tx: string }) => api.pickPayment(loan, tx),
    () => notify(ru.crud.saved),
  );
  if (!items.length) return null;
  const name = (id: string) => loans.find((l) => l.id === id)?.name ?? id;
  return (
    <div>
      <h3 className="nav-small">
        <strong>{t.unassignedTitle(items.length)}</strong>
      </h3>
      <p className="nav-small">{t.unassignedHint}</p>
      {items.map((x) => (
        <div className="nav-live-row" key={x.transactionId}>
          <div>
            <DayButton date={x.date}>{formatDay(x.date)}</DayButton> · {x.merchant}
          </div>
          <strong>{money(x.amount)}</strong>
          <Select
            aria-label={t.unassignedPick}
            defaultValue=""
            disabled={pick.isPending}
            onChange={(e) =>
              e.target.value && pick.mutate({ loan: e.target.value, tx: x.transactionId })
            }
          >
            <option value="" disabled>
              {t.unassignedPick}
            </option>
            {x.loans.map((id) => (
              <option key={id} value={id}>
                {name(id)}
              </option>
            ))}
          </Select>
        </div>
      ))}
      <FormError error={pick.error} />
    </div>
  );
}

/** Loans and instalments on the debts screen: the debt left, early repayments, payments waiting for a pick. */
export function LiveLoans({ notify }: { notify: (m: string) => void }) {
  const loans = useQuery(q.loans);
  const data = loans.data;
  return (
    <Panel title={t.loansTitle} anchor="loans">
      {loans.isPending ? (
        <p className="nav-small">{ru.common.loading}</p>
      ) : loans.isError ? (
        <p className="nav-error" role="alert">
          {loans.error.message}
        </p>
      ) : !data?.items.length ? (
        <Missing>{t.loansEmpty}</Missing>
      ) : (
        <>
          <p className="nav-small">
            {data.debtLeft != null
              ? t.loansTotal(money(data.debtLeft), data.known, data.items.length)
              : t.debtUnknown}
          </p>
          <Unassigned items={data.unassigned} loans={data.items} notify={notify} />
          {data.items.map((l) => (
            <LoanCard key={l.id} loan={l} />
          ))}
          <p className="nav-small">{t.loansExtraNote}</p>
        </>
      )}
    </Panel>
  );
}
