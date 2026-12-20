import { useQuery } from "@tanstack/react-query";
import { anchorId } from "@/shared/lib/nav-target";
import { api, q } from "@/shared/api/client";
import type { Loan, UnassignedLoanPayment } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { DayButton } from "@/entities/day/DayButton";
import { Panel } from "@/shared/ui/shared";
import { useUrlParam } from "@/shared/routing/url-state";
import { LoanDialog, repaidShare } from "@/features/loan/LoanDialog";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";
import { Select } from "@/shared/ui/select";

const t = ru.debts;

/** What the bank's debt certificate said about the loan. */
function CertificateLine({ loan }: { loan: Loan }) {
  if (!loan.certificateOn) return null;
  return (
    <span className={loan.overdue ? "nav-small nav-danger" : "nav-small"}>
      {ru.cert.onLoan(formatDay(loan.certificateOn))}
      {loan.overdue == null
        ? ""
        : `: ${loan.overdue > 0 ? ru.cert.overdue(money(loan.overdue)) : ru.cert.noOverdue}`}
    </span>
  );
}

/** One loan as a card: the window with the calendar, the schedule, the penalties and «what if» opens on a click. */
function LoanCard({ loan, onOpen }: { loan: Loan; onOpen: () => void }) {
  const share = repaidShare(loan);
  return (
    <button
      type="button"
      className="nav-loan-card"
      id={anchorId(`loan-${loan.id}`)}
      onClick={onOpen}
    >
      <span className="nav-loan-head">
        <strong>{loan.name}</strong>
        <span className="nav-small">{t.loanKind[loan.kind]}</span>
      </span>
      {loan.debtLeft != null ? (
        <span className="nav-loan-sum">
          {money(loan.debtLeft)} <span className="nav-small">{t.loanLeft.toLowerCase()}</span>
        </span>
      ) : (
        <span className="nav-small">{t.loanLeftUnknown}</span>
      )}
      {share != null && (
        <span className="nav-loan-bar" aria-hidden="true">
          <i style={{ width: `${Math.round(share * 100)}%` }} />
        </span>
      )}
      <span className="nav-small">
        {loan.next
          ? `${t.loanNextTitle}: ${money(loan.next.amount)}, ${formatDay(loan.next.date)}`
          : t.loanPayment(money(loan.payment), loan.dayOfMonth)}
        {loan.next?.overdue ? ` · ${t.loanNextOverdue}` : ""}
      </span>
      <CertificateLine loan={loan} />
    </button>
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
  const [openId, setOpenId] = useUrlParam("loan");
  const opened = data?.items.find((l) => l.id === openId) ?? null;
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
            <LoanCard key={l.id} loan={l} onOpen={() => setOpenId(l.id)} />
          ))}
          <LoanDialog
            loan={opened}
            open={!!openId && (!!opened || !loans.isPending)}
            onClose={() => setOpenId("")}
            notify={notify}
          />
          <p className="nav-small">{t.loansExtraNote}</p>
        </>
      )}
    </Panel>
  );
}
