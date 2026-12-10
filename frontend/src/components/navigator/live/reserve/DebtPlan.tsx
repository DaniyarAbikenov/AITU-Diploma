import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import type { DebtPlanVariant, DebtStrategy } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatMonth } from "@/lib/navigator-live";
import { money } from "../../model";
import { NumberRef } from "../../explain/NumberRef";
import { Panel } from "../../shared";
import { Missing } from "../common";
import type { LiveProps } from "../types";
import { MoneyInput } from "@/components/ui/money-input";

const t = ru.reserve.debts;
const months = ru.reserve.months;
const STRATEGIES: DebtStrategy[] = ["avalanche", "snowball"];

const when = (d: string | null) => (d ? formatMonth(d) : "—");

function Compare({ plans }: { plans: Partial<Record<DebtStrategy, DebtPlanVariant>> }) {
  const cols = (["minimum", "avalanche", "snowball"] as const).filter((k) => plans[k]);
  return (
    <div className="nv-scroll">
      <table className="rs-table">
        <thead>
          <tr>
            <th scope="col" />
            {cols.map((k) => (
              <th scope="col" className="rs-num" key={k}>
                {t.strategy[k]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">{t.freeDate}</th>
            {cols.map((k) => (
              <td className="rs-num" key={k}>
                {plans[k]!.months === null ? "—" : when(plans[k]!.debtFreeDate)}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row">{t.interest}</th>
            {cols.map((k) => (
              <td className="rs-num" key={k}>
                {money(plans[k]!.interest)}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row">{t.savedMonths}</th>
            {cols.map((k) => (
              <td className="rs-num" key={k}>
                {k === "minimum" || plans[k]!.monthsSaved == null
                  ? "—"
                  : months(plans[k]!.monthsSaved!)}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row">{t.savedMoney}</th>
            {cols.map((k) => (
              <td className="rs-num" key={k}>
                {k === "minimum" || plans[k]!.interestSaved == null
                  ? "—"
                  : money(plans[k]!.interestSaved!)}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

/** Debt payoff: avalanche and snowball against minimum payments, and «what if I pay N more a month». */
export function DebtPlan({ go }: Pick<LiveProps, "go">) {
  const [text, setText] = useState("");
  const [extra, setExtra] = useState(0);
  const [strategy, setStrategy] = useState<DebtStrategy>("avalanche");
  useEffect(() => {
    const n = Number(text);
    const timer = setTimeout(() => setExtra(Number.isFinite(n) && n > 0 ? Math.round(n) : 0), 400);
    return () => clearTimeout(timer);
  }, [text]);
  const { data: p, isPending, error } = useQuery(q.debtPlan(extra));
  const chosen = p?.plans[strategy];
  const minimum = p?.plans.minimum;
  return (
    <Panel title={t.title}>
      <p className="nav-small">{t.lead}</p>
      {isPending && <p className="nav-small">{ru.common.loading}</p>}
      {error && (
        <p className="nav-error" role="alert">
          {error.message}
        </p>
      )}
      {p && p.debts.length === 0 && (
        <Missing action={t.fix} onAction={() => go("payments", { focus: "obligations" })}>
          {t.none}
        </Missing>
      )}
      {p && p.debts.length > 0 && (
        <>
          <ul className="rs-list">
            {p.debts.map((d) => {
              const m = minimum?.debts.find((x) => x.id === d.id)?.closedMonth ?? null;
              return (
                <li key={d.id}>
                  <strong>{d.name}</strong>: {t.balance.toLowerCase()} {money(d.balance)}
                  {d.estimated ? ` (${t.estimated})` : ""}, {t.payment.toLowerCase()}{" "}
                  {money(d.payment)}, {t.rate(d.rate)}
                  {m !== null && (
                    <>
                      {" · "}
                      <NumberRef id="debt_months" refId={d.id}>
                        {months(m)}
                      </NumberRef>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
          <div className="rs-inline">
            <label className="nav-field">
              {t.extra}
              <MoneyInput
                inputMode="numeric"
                min={0}
                step={1000}
                value={text}
                placeholder="0"
                onValueChange={(v) => setText(v)}
              />
            </label>
          </div>
          <p className="nav-small">{t.extraHint}</p>
          {extra > 0 && p.limitChangeNow !== undefined && p.limitChangeNow < 0 && (
            <p className="nav-small">{t.limitNow(money(Math.abs(p.limitChangeNow)))}</p>
          )}
          <Compare plans={p.plans} />
          <div className="rs-chips" role="group" aria-label={t.order}>
            {STRATEGIES.map((k) => (
              <button
                key={k}
                type="button"
                className="nav-secondary"
                aria-pressed={strategy === k}
                onClick={() => setStrategy(k)}
              >
                {t.strategy[k]}
              </button>
            ))}
          </div>
          {chosen && (
            <ol className="rs-list" aria-label={t.order}>
              {chosen.debts.map((d) => (
                <li key={d.id}>
                  <strong>{d.name}</strong>: {d.closedDate ? t.closes(when(d.closedDate)) : t.never}
                  {d.freedMonthly !== null && d.limitGainDaily !== null && (
                    <>
                      {"; "}
                      {t.frees(money(d.freedMonthly), money(d.limitGainDaily))}
                      {d.cushionMonthsAfter !== null &&
                        `, ${t.cushionAfter(months(d.cushionMonthsAfter))}`}
                    </>
                  )}
                </li>
              ))}
            </ol>
          )}
        </>
      )}
      {p && p.skipped.length > 0 && (
        <>
          <p className="nav-small">{t.skipped}:</p>
          <ul className="rs-list">
            {p.skipped.map((s) => (
              <li key={s.id}>
                {s.name}: {s.reason}
              </li>
            ))}
          </ul>
        </>
      )}
      {p?.notes.map((n) => (
        <p className="nav-small" key={n}>
          {n}
        </p>
      ))}
    </Panel>
  );
}
