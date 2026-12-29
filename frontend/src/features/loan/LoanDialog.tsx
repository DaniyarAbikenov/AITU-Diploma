import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { Loan, LoanPrepay } from "@/shared/api/types";
import { Chart, alpha } from "@/shared/ui/charts";
import {
  Dialog,
  DialogActions,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/ui/dialog";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";
import { ru } from "@/shared/i18n/ru";
import { formatMoneyShort, formatMonth } from "@/shared/lib/format";
import { localeOf } from "@/shared/i18n/lang";
import { formatDay, formatMonth as monthName } from "@/shared/lib/navigator-live";
import { addDays, todayIn } from "@/shared/lib/safe-to-spend";
import { money } from "@/shared/model/model";
import { DayButton } from "@/entities/day";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { writeUrl } from "@/shared/routing/url-state";
import { FormError, ObligationDialog } from "@/features/forms";

const t = ru.debts;
const DAY = 86_400_000;

/** Opens the window of a loan from any block of the screen (the address keeps it: ?loan=<id>). */
export function openLoan(id: string) {
  writeUrl({ loan: id }, "replace");
  window.dispatchEvent(new PopStateEvent("popstate"));
}

const daysTo = (iso: string) => Math.round((Date.parse(iso) - Date.parse(todayIn())) / DAY);

/** Share of the amount borrowed that is already repaid, 0..1; null when the amount or the debt is unknown. */
export const repaidShare = (l: Pick<Loan, "principal" | "debtLeft">) =>
  l.principal && l.principal > 0 && l.debtLeft != null
    ? Math.min(1, Math.max(0, 1 - l.debtLeft / l.principal))
    : null;

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="nav-loan-section">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

function NextPayment({ loan }: { loan: Loan }) {
  const n = loan.next;
  if (!n) return <p className="nav-small">{t.loanNextNone}</p>;
  const d = daysTo(n.date);
  return (
    <div className={`nav-loan-next${n.overdue ? " is-late" : ""}`}>
      <strong className="nav-large">{money(n.amount)}</strong>
      <span>
        <DayButton date={n.date}>{formatDay(n.date)}</DayButton>
        {" · "}
        {n.overdue ? t.loanNextOverdue : t.loanNextIn(d)}
      </span>
    </div>
  );
}

function ScheduleChart({ loan }: { loan: Loan }) {
  const rows = (loan.schedule ?? []).slice(0, 60);
  return (
    <Chart
      height={200}
      label={t.loanScheduleChart}
      option={(p) => ({
        grid: { left: 8, right: 8, top: 24, bottom: 8, containLabel: true },
        textStyle: { fontFamily: "Golos Text", color: p["muted-foreground"] },
        legend: {
          top: 0,
          textStyle: { color: p["muted-foreground"] },
          itemWidth: 10,
          itemHeight: 10,
        },
        tooltip: {
          trigger: "axis",
          backgroundColor: p.card,
          borderColor: p.border,
          textStyle: { color: p.foreground, fontFamily: "Golos Text" },
        },
        xAxis: {
          type: "category",
          data: rows.map((r) => formatMonth(r.month, true)),
          axisLabel: { hideOverlap: true },
        },
        yAxis: [
          {
            type: "value",
            axisLabel: { formatter: (v: number) => formatMoneyShort(v) },
            splitLine: { lineStyle: { color: p.border } },
          },
          { type: "value", show: false, min: 0 },
        ],
        series: [
          {
            name: t.loanPrincipalPart,
            type: "bar",
            stack: "pay",
            data: rows.map((r) => r.principal),
            itemStyle: { color: alpha(p.primary, 0.85) },
          },
          {
            name: t.loanInterestPart,
            type: "bar",
            stack: "pay",
            data: rows.map((r) => r.interest),
            itemStyle: { color: p["muted-foreground"] },
          },
          {
            name: t.loanLeftSeries,
            type: "line",
            yAxisIndex: 1,
            data: rows.map((r) => r.left),
            symbol: "none",
            lineStyle: { color: p.foreground, width: 2 },
          },
        ],
      })}
    />
  );
}

function Schedule({ loan }: { loan: Loan }) {
  const rows = loan.schedule ?? [];
  if (!rows.length) return <p className="nav-small">{t.loanScheduleNone}</p>;
  return (
    <>
      <ScheduleChart loan={loan} />
      {loan.scheduleInterest ? (
        <p className="nav-small">{t.loanScheduleInterest(money(loan.scheduleInterest))}</p>
      ) : null}
      <details className="nav-small">
        <summary>{t.loanScheduleRows(rows.length)}</summary>
        <div className="nav-loan-table" role="table">
          {rows.map((r) => (
            <div className="nav-loan-line" role="row" key={r.n}>
              <span>{formatMonth(r.month, true)}</span>
              <strong>{money(r.payment)}</strong>
              <span>
                {t.loanInterestPart.toLowerCase()} {money(r.interest)}
              </span>
              <span>
                {t.loanLeftSeries.toLowerCase()} {money(r.left)}
              </span>
            </div>
          ))}
        </div>
      </details>
      <p className="nav-small">{t.loanScheduleNote}</p>
    </>
  );
}

/** Paid payments (newest first) and the next ones by the schedule. */
function Calendar({ loan }: { loan: Loan }) {
  const coming = (loan.schedule ?? []).slice(0, 4);
  const more = (loan.schedule?.length ?? 0) - coming.length;
  const past = loan.payments.filter((p) => p.planned > 0).slice(0, 4);
  if (!coming.length && !past.length) return <p className="nav-small">{t.loanCalendarEmpty}</p>;
  return (
    <ol className="nav-loan-cal">
      {coming.map((r) => (
        <li key={r.date}>
          <DayButton date={r.date}>{formatDay(r.date)}</DayButton>
          <strong>{money(r.payment)}</strong>
        </li>
      ))}
      {more > 0 && <li className="nav-small">{t.loanCalendarMore(more)}</li>}
      {past.map((p) => (
        <li key={p.transactionId} className="is-done">
          <DayButton date={p.date}>{formatDay(p.date)}</DayButton>
          <span>
            {t.loanCalendarDone} · {money(p.planned)}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Penalty({ loan, onEdit }: { loan: Loan; onEdit: () => void }) {
  const none = loan.lateFee == null && loan.lateRateDay == null;
  return (
    <>
      <dl className="nav-loan-facts">
        <dt>{t.loanPenaltyFee}</dt>
        <dd>{loan.lateFee != null ? money(loan.lateFee) : t.loanPenaltyNone}</dd>
        <dt>{t.loanPenaltyRate}</dt>
        <dd>
          {loan.lateRateDay != null ? t.loanPenaltyRateValue(loan.lateRateDay) : t.loanPenaltyNone}
        </dd>
      </dl>
      {loan.lateExample != null && (
        <p className="nav-small">{t.loanPenaltyExample(money(loan.lateExample))}</p>
      )}
      {none && <p className="nav-small">{t.loanPenaltyHint}</p>}
      <button type="button" className="nav-secondary" onClick={onEdit}>
        {t.loanEditPenalty}
      </button>
    </>
  );
}

/** «6 января 2027»: the year is shown, a repayment is planned across the new year. */
const dayYear = (iso: string) =>
  new Date(iso + "T12:00:00Z").toLocaleDateString(localeOf(), {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

/** The day `months` months before `iso`, the day of the month kept as far as the month has it. */
function monthsBefore(iso: string, months: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const first = new Date(Date.UTC(y, m - 1 - months, 1));
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate();
  return new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), Math.min(d, last)))
    .toISOString()
    .slice(0, 10);
}

function Result({ r, endsAt }: { r: LoanPrepay; endsAt?: string | null }) {
  const term = (m: number | null) =>
    m == null ? t.loanWhatIfNever : m === 0 ? t.loanWhatIfClosed : t.loanMonths(m);
  const saved =
    r.monthsBefore != null && r.monthsAfter != null ? r.monthsBefore - r.monthsAfter : 0;
  const gap = r.gap;
  return (
    <div className="nav-loan-result" aria-live="polite">
      {gap && (
        <p className={gap.firstNegative ? "nav-error" : undefined}>
          {gap.firstNegative
            ? t.loanWhatIfGap(
                dayYear(gap.firstNegative),
                money(gap.minBalance),
                dayYear(gap.minDate),
              )
            : t.loanWhatIfGapNone(money(gap.minBalance), dayYear(gap.minDate), dayYear(gap.until))}
          {gap.firstNegative && gap.firstNegative === gap.firstNegativeWithout
            ? ` ${t.loanWhatIfGapAnyway(dayYear(gap.firstNegative))}`
            : ""}
        </p>
      )}
      <p>
        {endsAt && saved > 0 && r.monthsAfter
          ? t.loanWhatIfEnds(dayYear(endsAt), dayYear(monthsBefore(endsAt, saved)))
          : t.loanWhatIfTerm2(term(r.monthsBefore), term(r.monthsAfter))}
      </p>
      {r.paymentAfter !== r.paymentBefore && (
        <p>{t.loanWhatIfPay2(money(r.paymentBefore), money(r.paymentAfter))}</p>
      )}
      {r.interestSaved > 0 && <p>{t.loanWhatIfSaved(money(r.interestSaved))}</p>}
    </div>
  );
}

/** Closes the loan by hand (the debt is 0 from the day) or takes that back. */
function Shut({ loan, notify }: { loan: Loan; notify: (m: string) => void }) {
  const done = loan.debtLeft === 0 && loan.endsAt != null;
  const close = useWrite(
    (on: string) => api.closeLoan(loan.id, on),
    () => notify(ru.crud.saved),
  );
  const reopen = useWrite(
    () => api.reopenLoan(loan.id),
    () => notify(ru.crud.saved),
  );
  if (done)
    return (
      <>
        <p className="nav-small">{t.loanShutDone(formatMonth(loan.endsAt!))}</p>
        <button
          type="button"
          className="nav-secondary"
          disabled={reopen.isPending}
          onClick={async () => (await confirmed(t.loanShutBackConfirm)) && reopen.mutate(undefined)}
        >
          {t.loanShutBack}
        </button>
        <FormError error={reopen.error} />
      </>
    );
  return (
    <form
      className="nav-form"
      onSubmit={async (e) => {
        e.preventDefault();
        const on = String(new FormData(e.currentTarget).get("on") || "") || undefined;
        if (on && (await confirmed(t.loanShutConfirm))) close.mutate(on);
      }}
    >
      <p className="nav-small">{t.loanShutHint}</p>
      <label className="nav-field">
        {t.loanShutOn}
        <DateInput name="on" max={todayIn()} defaultValue={todayIn()} required />
      </label>
      <button type="submit" className="nav-secondary" disabled={close.isPending}>
        {t.loanShutGo}
      </button>
      <FormError error={close.error} />
    </form>
  );
}

function WhatIf({ loan }: { loan: Loan }) {
  const [result, setResult] = useState<LoanPrepay | null>(null);
  const run = useMutation({
    mutationFn: (f: FormData) =>
      api.prepayLoan(loan.id, {
        amount: Number(f.get("amount")),
        afterPayments: 0,
        on: String(f.get("on") || "") || undefined,
        mode: f.get("mode") === "payment" ? "payment" : "term",
      }),
    onSuccess: setResult,
  });
  if (loan.debtLeft == null) return <p className="nav-small">{t.loanWhatIfNeedDebt}</p>;
  return (
    <form
      className="nav-form"
      onChange={() => setResult(null)}
      onSubmit={(e) => {
        e.preventDefault();
        run.mutate(new FormData(e.currentTarget));
      }}
    >
      <label className="nav-field">
        {t.loanWhatIfAmount}
        <MoneyInput name="amount" min={1} required />
      </label>
      <label className="nav-field">
        {t.loanWhatIfOn}
        <DateInput name="on" min={todayIn()} defaultValue={addDays(todayIn(), 1)} required />
      </label>
      {loan.kind === "credit" && (
        <label className="nav-field">
          {t.loanWhatIfMode}
          <Select name="mode" defaultValue="term">
            <option value="term">{t.loanWhatIfTerm}</option>
            <option value="payment">{t.loanWhatIfPayment}</option>
          </Select>
        </label>
      )}
      <button type="submit" className="nav-secondary" disabled={run.isPending}>
        {t.loanWhatIfGo}
      </button>
      <FormError error={run.error} />
      {result && <Result r={result} endsAt={loan.endsAt} />}
    </form>
  );
}

/** The window of one loan: everything in it is the server's (GET /loans, POST /loans/{id}/prepay). */
export function LoanDialog({
  loan,
  open,
  onClose,
  notify,
}: {
  loan: Loan | null;
  open: boolean;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const obs = useQuery(q.obligations);
  const [editing, setEditing] = useState(false);
  const edit = obs.data?.find((o) => o.id === loan?.id) ?? null;
  const share = loan ? repaidShare(loan) : null;
  return (
    <>
      <Dialog open={open && !editing} onOpenChange={(v) => !v && onClose()}>
        <DialogContent
          className="navigator nav-dialog nav-loan-dialog"
          aria-describedby={undefined}
        >
          <DialogHeader>
            <DialogTitle>{loan ? loan.name : t.loansTitle}</DialogTitle>
            <DialogDescription>
              {loan
                ? `${t.loanKind[loan.kind]} · ${loan.kind === "credit" ? (loan.interestRate != null ? t.loanRate(loan.interestRate) : t.loanRateNone) : t.loanPayment(money(loan.payment), loan.dayOfMonth)}`
                : t.loanNotFound}
            </DialogDescription>
          </DialogHeader>
          {loan && (
            <>
              <div className="nav-loan-hero">
                {loan.debtLeft != null ? (
                  <>
                    <span className="nav-small">{t.loanLeft}</span>
                    <strong className="nav-large">{money(loan.debtLeft)}</strong>
                    {loan.debtEstimated && <span className="nav-small">{t.loanLeftEstimated}</span>}
                  </>
                ) : (
                  <span className="nav-small">{t.loanLeftUnknown}</span>
                )}
                {share != null && loan.principal != null && (
                  <>
                    <div className="nav-loan-bar" aria-hidden="true">
                      <i style={{ width: `${Math.round(share * 100)}%` }} />
                    </div>
                    <span className="nav-small">
                      {t.loanPaidShare(`${Math.round(share * 100)} %`, money(loan.principal))}
                    </span>
                  </>
                )}
                {loan.closesAt && (
                  <span className="nav-small">{t.loanClosesAt(monthName(loan.closesAt))}</span>
                )}
              </div>
              <Section title={t.loanNextTitle}>
                <NextPayment loan={loan} />
              </Section>
              <Section title={t.loanCalendarTitle}>
                <Calendar loan={loan} />
              </Section>
              <Section title={t.loanScheduleTitle}>
                <Schedule loan={loan} />
              </Section>
              <Section title={t.loanPenaltyTitle}>
                <Penalty loan={loan} onEdit={() => setEditing(true)} />
              </Section>
              <Section title={t.loanWhatIf}>
                <WhatIf loan={loan} />
              </Section>
              <Section title={t.loanShutTitle}>
                <Shut loan={loan} notify={notify} />
              </Section>
              <DialogActions>
                <button
                  type="button"
                  className="nav-secondary"
                  onClick={() => setEditing(true)}
                  disabled={!edit}
                >
                  {t.loanEdit}
                </button>
                <button type="button" className="nav-primary" onClick={onClose}>
                  {t.loanClose}
                </button>
              </DialogActions>
            </>
          )}
          {!loan && (
            <DialogActions>
              <button type="button" className="nav-primary" onClick={onClose}>
                {t.loanClose}
              </button>
            </DialogActions>
          )}
        </DialogContent>
      </Dialog>
      <ObligationDialog
        value={editing ? edit : null}
        onClose={() => setEditing(false)}
        notify={notify}
      />
    </>
  );
}
