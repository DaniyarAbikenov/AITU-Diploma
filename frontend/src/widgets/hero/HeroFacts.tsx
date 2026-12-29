import { ru } from "@/shared/i18n/ru";
import { bankName } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { formatDay } from "@/shared/lib/navigator-live";
import { addDays, nextMonthly } from "@/shared/lib/safe-to-spend";
import { inTenge } from "@/shared/lib/plan-currency";
import type { MoneyPlan } from "@/shared/api/types";
import { money, moneyIn } from "@/shared/model/model";
import { FactRows } from "@/shared/ui/FactChip";
import type { LiveProps } from "@/shared/model/types";

const t = ru.plan.hero;
type Plan = NonNullable<MoneyPlan["plan"]>;

/** Where the chance under the limit comes from, and why it can be low next to an ordinary limit. */
export function ChanceFact({ limit }: { limit: number }) {
  return (
    <>
      <p className="nav-small">{t.chanceHow(money(limit))}</p>
    </>
  );
}

export function LateFact({ sum }: { sum: number }) {
  return (
    <>
      <p className="nav-small">{t.lateHow(money(sum))}</p>
    </>
  );
}

/** What lies behind «на счетах»: the accounts of the limit with their available money. */
export function AccountsFact({
  data,
  onOpen,
  onSplit,
}: {
  data: MoneyPlan;
  onOpen: () => void;
  /** a one-off income is whole in the limit: keep a part aside again */ onSplit?: () => void;
}) {
  return (
    <>
      <FactRows
        rows={[
          ...data.liquidAccounts.map((a): [string, React.ReactNode] => [
            `${bankName(a.bank)} · ${a.name}`,
            a.currency === "KZT"
              ? money(a.amountKzt)
              : `${moneyIn(a.amount, a.currency)} ≈ ${money(a.amountKzt)}`,
          ]),
          [t.total, money(data.liquid ?? 0)],
        ]}
      />
      <p className="nav-small">{t.notIncluded}</p>
      {onSplit && (
        <button type="button" className="nav-text-button" onClick={onSplit}>
          {t.windfallBack}
        </button>
      )}
      <button type="button" className="nav-text-button" onClick={onOpen}>
        {t.openAccounts}
      </button>
    </>
  );
}

/** The two nearest payments after the limit's horizon: the server lists only those inside it. */
function later({ obligations, planned }: LiveProps, until: string) {
  const from = addDays(until, 1);
  const monthly = obligations
    .filter((o) => o.confirmed && !o.rejected)
    .map((o) => ({
      date: nextMonthly(from, o.dayOfMonth),
      name: o.name,
      amount: inTenge(o, o.amount),
      endsAt: o.endsAt,
    }))
    .filter((p) => !p.endsAt || p.date.slice(0, 7) <= p.endsAt);
  const once = planned
    .filter((p) => p.direction === "expense" && p.left > 0 && p.dueOn >= from)
    .map((p) => ({ date: p.dueOn, name: p.name, amount: inTenge(p, p.left) }));
  return [...monthly, ...once].sort((a, b) => a.date.localeCompare(b.date)).slice(0, 2);
}

export function PaymentsFact({
  props,
  p,
  onOpen,
}: {
  props: LiveProps;
  p: Plan;
  onOpen: () => void;
}) {
  const inside = p.payments ?? [];
  const after = inside.length ? [] : later(props, p.until);
  return (
    <>
      {p.tags.includes("currency") && <p className="nav-small">{t.currency}</p>}
      {!!p.skipped?.length && (
        <p className="nav-small">
          {t.skipped(p.skipped.map((x) => `${x.name}, ${money(x.amount)}`).join("; "))}
        </p>
      )}
      {p.mode !== "normal" && <PaymentOrder p={p} />}
      {p.mode !== "normal" && p.paymentOrder.length ? null : inside.length ? (
        <FactRows
          rows={[
            ...inside.map((x): [string, string] => [
              `${formatDate(x.date)} · ${x.name}`,
              money(x.amount),
            ]),
            [t.total, money(p.committed)],
          ]}
        />
      ) : (
        <>
          <p>{t.noPayments}</p>
          {after.length > 0 && (
            <>
              <p className="nav-small">{t.later}</p>
              <FactRows
                rows={after.map((x) => [`${formatDate(x.date)} · ${x.name}`, money(x.amount)])}
              />
            </>
          )}
        </>
      )}
      <button type="button" className="nav-text-button" onClick={onOpen}>
        {t.openPayments}
      </button>
    </>
  );
}

/** The money does not cover every payment: which ones it does, in the server's order. */
function PaymentOrder({ p }: { p: Plan }) {
  if (!p.paymentOrder.length) return null;
  return (
    <>
      <h3>{t.orderTitle}</h3>
      <p className="nav-small">{t.order(money(p.paymentsCover), money(p.committed))}</p>
      <FactRows
        rows={[
          ...p.paymentOrder.map((x): [React.ReactNode, string] => [
            <>
              {formatDate(x.date)} · {x.name}
              <small className="nav-small"> · {x.covered ? t.covered : t.notCovered}</small>
            </>,
            money(x.amount),
          ]),
          [t.total, money(p.committed)],
        ]}
      />
      <p className="nav-small">{t.orderNote}</p>
    </>
  );
}

export function NeedsFact({ data, p, onOpen }: { data: MoneyPlan; p: Plan; onOpen: () => void }) {
  return (
    <>
      {data.needs.length ? (
        <FactRows
          rows={[
            ...data.needs.map((n): [React.ReactNode, string] => [
              <>
                {n.name}
                {n.skipped && <small className="nav-small"> · {t.alreadyPayment}</small>}
              </>,
              t.aDay(money(n.perDay)),
            ]),
            [t.perDay, money(data.needToday ?? 0)],
            [t.forPeriod(formatDay(p.until)), money(p.needs)],
          ]}
        />
      ) : p.needsSource === "stated" ? null : (
        <FactRows
          rows={[
            [t.needsFrom[p.needsSource], t.aDay(money(p.needsDaily))],
            [t.forPeriod(formatDay(p.until)), money(p.needs)],
          ]}
        />
      )}
      {!!p.dependents && <p className="nav-small">{t.dependents(p.dependents)}</p>}
      <button type="button" className="nav-text-button" onClick={onOpen}>
        {data.needs.length ? t.editNeeds : ru.plan.addNeeds}
      </button>
    </>
  );
}

/** The planned incomes the limit counts that have not arrived yet: the limit rests on them, so the screen lists them. */
export function IncomeFact({ p }: { p: Plan }) {
  return (
    <>
      <FactRows
        rows={[
          ...p.incoming.map((x): [string, string] => [formatDate(x.date), `+${money(x.amount)}`]),
          [t.total, `+${money(incomingSum(p))}`],
        ]}
      />
      <p className="nav-small">{t.incomeNote(formatDay(p.until))}</p>
    </>
  );
}

const incomingSum = (p: Plan) => p.incoming.reduce((sum, x) => sum + x.amount, 0);

/** Adds up to the limit the way the server counts it: the money of the tightest day ÷ its number (`tightDay`). */
export function FreeFact({ data, p }: { data: MoneyPlan; p: Plan }) {
  const whole = !p.tightDay || p.tightDay >= p.days;
  const days = whole ? p.days : p.tightDay;
  const day = formatDay(addDays(p.until, days - p.days));
  const rows: [string, string][] = [[t.onAccounts, money(data.liquid ?? 0)]];
  if (data.protected > 0) rows.push([ru.plan.protected, `−${money(data.protected)}`]);
  const payments = whole ? p.committed : p.tightPayments;
  const needs = whole ? p.needs : p.tightNeeds;
  rows.push([
    whole ? t.payments : t.paymentsTill(day),
    payments ? `−${money(payments)}` : money(0),
  ]);
  if (needs > 0) rows.push([ru.plan.needs(day), `−${money(needs)}`]);
  if (p.tightIncome > 0) rows.push([t.incomeRow(day), `+${money(p.tightIncome)}`]);
  rows.push([whole ? t.left : t.leftOn(day), money(p.tightLeft)]);
  rows.push([t.days, ru.common.days(days)]);
  rows.push([t.freeADay, money(p.freeDaily)]);
  return (
    <>
      <FactRows rows={rows} />
      {!whole && <p className="nav-small">{t.restNotTighter}</p>}
      {p.incoming.length > 0 && <p className="nav-small">{t.incomeNote(formatDay(p.until))}</p>}
      <p className="nav-small">{ru.live.home.excluded}</p>
      <p className="nav-small">
        {p.horizon === "income"
          ? ru.live.home.safeIncome
          : ru.live.home.safeFixed(ru.common.days(p.days))}
      </p>
      {data.liquidForeign > 0 && (
        <p className="nav-small">{ru.plan.foreign(money(data.liquidForeign))}</p>
      )}
    </>
  );
}

export function ProtectedFact({ data }: { data: MoneyPlan }) {
  return (
    <>
      <FactRows
        rows={[
          ...data.protectedItems.map((x): [string, string] => [x.name, money(x.amount)]),
          [t.total, money(data.protected)],
        ]}
      />
      <p className="nav-small">{t.protectedHint}</p>
    </>
  );
}
