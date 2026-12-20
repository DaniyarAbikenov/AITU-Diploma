import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { IdeaDecision, IncomeSource, Loan } from "@/shared/api/types";
import { CompareChart } from "@/shared/ui/charts";
import { EstimateNote } from "@/shared/ui/kit";
import { DateInput } from "@/shared/ui/date-input";
import { MoneyInput } from "@/shared/ui/money-input";
import { NumberInput } from "@/shared/ui/number-input";
import { Select } from "@/shared/ui/select";
import { ru } from "@/shared/i18n/ru";
import { formatPercent } from "@/shared/lib/format";
import {
  blankDecision,
  blankForm,
  endOfMonth,
  loanLine,
  plan,
  verdict,
  type CompareForm,
  type Scenario,
} from "@/shared/lib/compare";
import { formatDay } from "@/shared/lib/navigator-live";
import { addDays, nextMonthly } from "@/shared/lib/safe-to-spend";
import { money } from "@/shared/model/model";
import { useOpenDay } from "@/entities/day/day-context";
import { Panel } from "@/shared/ui/shared";

const t = ru.live.compare;
const fmt = { money, day: formatDay, percent: (v: number) => formatPercent(v) };
/** How many month ends ahead the comparison can stop at (the server takes up to 180 days). */
const AHEAD = [1, 2, 4];

/** The next payout of the largest confirmed income after this month: the obvious thing to wait for. */
function nextPayout(incomes: IncomeSource[], today: string) {
  const main = incomes
    .filter((i) => i.confirmed && !i.rejected)
    .sort((a, b) => b.amount - a.amount)[0];
  const monthEnd = endOfMonth(today, 0);
  return main ? nextMonthly(addDays(monthEnd, 1), main.dayOfMonth) : addDays(monthEnd, 5);
}

/** «Сравнить два варианта»: the same forecast with one choice or the other (services/decisions, SoT-018). */
export function Compare({ today, incomes }: { today: string; incomes: IncomeSource[] }) {
  const loans = useQuery(q.loans);
  const rates = useQuery(q.rates);
  const openDay = useOpenDay();
  const usd = rates.data?.rates.find((r) => r.currency === "USD")?.rate ?? null;
  const loanItems = loans.data?.items ?? [];
  const [picked, setScenario] = useState<Scenario | null>(null);
  const scenario: Scenario = picked ?? (loanItems.length ? "loan" : "usd");
  const [ahead, setAhead] = useState(1);
  const until = endOfMonth(today, ahead);
  const [edited, setForm] = useState<Partial<CompareForm>>({});
  // a salary in dollars is what is usually exchanged: its sum and its next day are offered
  const salary = incomes.find((i) => i.confirmed && !i.rejected && i.currency === "USD");
  const form: CompareForm = {
    ...blankForm(today, nextPayout(incomes, today), usd),
    ...(salary && { usd: salary.amount, got: nextMonthly(today, salary.dayOfMonth) }),
    // a repayment needs the debt's remainder: start with a loan that has one
    loanId: (loanItems.find((l) => l.debtLeft != null) ?? loanItems[0])?.id ?? null,
    ...edited,
  };
  const patch = (p: Partial<CompareForm>) => setForm((f) => ({ ...f, ...p }));
  const ask = plan(scenario, form, today, formatDay);
  const wanted = ask ? JSON.stringify([until, ask.variants]) : "";
  const [key, setKey] = useState(wanted);
  useEffect(() => {
    const timer = setTimeout(() => setKey(wanted), 400);
    return () => clearTimeout(timer);
  }, [wanted]);
  const run = useQuery({
    queryKey: ["compare", key],
    queryFn: () => {
      const [end, variants] = JSON.parse(key) as [string, IdeaDecision[][]];
      return api.compare(end, variants);
    },
    enabled: !!key,
    placeholderData: (prev) => prev,
  });
  const data = ask && run.data ? run.data : null;
  const [first, ...rest] = data?.variants ?? [];
  // the second variant may come twice: at the lowest and at the highest rate
  const second = ask && rest.length === (ask.range ? 2 : 1) ? rest : null;
  return (
    <Panel title={t.title} anchor="ideas">
      <div className="nav-mode-switch" role="group" aria-label={t.scenario}>
        {(["loan", "usd", "own"] as const)
          .filter((s) => s !== "loan" || loanItems.length > 0)
          .map((s) => (
            <button
              key={s}
              type="button"
              className={scenario === s ? "active" : ""}
              aria-pressed={scenario === s}
              onClick={() => setScenario(s)}
            >
              {t.scenarios[s]}
            </button>
          ))}
      </div>
      <div className="nav-idea-fields">
        {scenario === "loan" && (
          <>
            <label className="nav-field">
              {t.loan}
              <Select
                value={form.loanId ?? ""}
                onChange={(e) => patch({ loanId: e.target.value || null })}
              >
                {loanItems.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                    {l.debtLeft != null ? ` · ${money(l.debtLeft)}` : ""}
                  </option>
                ))}
              </Select>
            </label>
            <Money label={t.repay} value={form.amount} onChange={(amount) => patch({ amount })} />
            <Day label={t.waitUntil} value={form.later} onChange={(later) => patch({ later })} />
          </>
        )}
        {scenario === "usd" && (
          <>
            <Money label={t.usd} value={form.usd} onChange={(usd) => patch({ usd })} />
            <Day label={t.got} value={form.got} onChange={(got) => patch({ got })} />
            <Day label={t.waitUntil} value={form.later} onChange={(later) => patch({ later })} />
            <Rate
              label={t.rateLow}
              value={form.rateLow}
              onChange={(rateLow) => patch({ rateLow })}
            />
            <Rate
              label={t.rateHigh}
              value={form.rateHigh}
              onChange={(rateHigh) => patch({ rateHigh })}
            />
          </>
        )}
      </div>
      {scenario === "usd" && <p className="nav-small">{t.usdHint}</p>}
      {scenario === "own" && <LaborReference />}
      {scenario === "own" && (
        <div className="nav-compare-own">
          {([0, 1] as const).map((i) => (
            <Own
              key={i}
              name={i ? "Б" : "А"}
              d={form.own[i]}
              today={today}
              loans={loanItems}
              onChange={(d) => {
                const own: CompareForm["own"] = [form.own[0], form.own[1]];
                own[i] = d;
                patch({ own });
              }}
            />
          ))}
        </div>
      )}
      <label className="nav-field nav-compare-until">
        {t.until}
        <Select value={String(ahead)} onChange={(e) => setAhead(Number(e.target.value))}>
          {AHEAD.map((n) => (
            <option key={n} value={String(n)}>
              {formatDay(endOfMonth(today, n))}
            </option>
          ))}
        </Select>
      </label>
      {!ask && <p className="nav-small">{t.fill}</p>}
      {ask && run.isError && (
        <p className="nav-error" role="alert">
          {run.error.message}
        </p>
      )}
      {ask && data && second && (
        <div className="nav-ideas-result" style={{ opacity: run.isFetching ? 0.6 : 1 }}>
          <p className="nav-compare-verdict">
            {verdict(
              ask.names,
              first.result,
              second.map((v) => v.result),
              data.until,
              fmt,
            )}
          </p>
          <table className="nav-ideas-table">
            <thead>
              <tr>
                <th />
                <th scope="col">{ask.names[0]}</th>
                <th scope="col">{ask.names[1]}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">{t.lowest}</th>
                {[first, second[0]].map((v, i) => (
                  <td key={i} className={v.result.minBalance < 0 ? "worse" : ""}>
                    <span className="nv-nowrap">{money(v.result.minBalance)}</span>
                    <small>{formatDay(v.result.minDate)}</small>
                  </td>
                ))}
              </tr>
              <tr>
                <th scope="row">{t.gap}</th>
                {[first, second[0]].map((v, i) => (
                  <td key={i} className={v.result.firstNegative ? "worse" : ""}>
                    {v.result.firstNegative
                      ? t.gapFrom(formatDay(v.result.firstNegative))
                      : t.noGap}
                  </td>
                ))}
              </tr>
              <tr>
                <th scope="row">{t.end(formatDay(data.until))}</th>
                <td>
                  <span className="nv-nowrap">{money(first.result.endBalance)}</span>
                </td>
                <td>
                  <span className="nv-nowrap">{money(second[0].result.endBalance)}</span>
                  {second[1] && (
                    <>
                      {" – "}
                      <span className="nv-nowrap">{money(second[1].result.endBalance)}</span>
                    </>
                  )}
                </td>
              </tr>
            </tbody>
          </table>
          <CompareChart
            names={ask.names}
            a={first.points}
            b={second[0].points}
            high={second[1]?.points}
            onDay={openDay}
          />
          {[first, second[0]].flatMap((v, i) =>
            v.loans.map((l) => (
              <p key={`${i}-${l.index}`} className="nav-small">
                {ask.names[i]}: {loanLine(l, fmt)}
              </p>
            )),
          )}
          <EstimateNote asOf={data.as_of} />
        </div>
      )}
    </Panel>
  );
}

const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="nav-field">
    {label}
    {children}
  </label>
);

const Money = (p: {
  label: string;
  value: number | null;
  onChange: (v: number | null) => void;
}) => (
  <Field label={p.label}>
    <MoneyInput value={p.value} onValueChange={(v) => p.onChange(v === "" ? null : Number(v))} />
  </Field>
);

const Day = (p: { label: string; value: string; onChange: (v: string) => void }) => (
  <Field label={p.label}>
    <DateInput value={p.value} onValueChange={(v) => v && p.onChange(v)} />
  </Field>
);

const Rate = (p: { label: string; value: number | null; onChange: (v: number | null) => void }) => (
  <Field label={p.label}>
    <NumberInput
      min={1}
      value={p.value ?? ""}
      onChange={(e) => p.onChange(e.target.value === "" ? null : Number(e.target.value))}
    />
  </Field>
);

/** One variant of «Свои»: nothing, or one decision. */
function Own({
  name,
  d,
  today,
  loans,
  onChange,
}: {
  name: string;
  d: IdeaDecision | null;
  today: string;
  loans: Loan[];
  onChange: (d: IdeaDecision | null) => void;
}) {
  const set = (p: Partial<IdeaDecision>) => d && onChange({ ...d, ...p });
  return (
    <fieldset className="nav-idea">
      <legend>{t.variant(name)}</legend>
      <div className="nav-idea-fields">
        <Field label={t.what}>
          <Select
            value={d?.type ?? ""}
            onChange={(e) =>
              onChange(
                e.target.value
                  ? blankDecision(e.target.value as IdeaDecision["type"], today, loans[0]?.id)
                  : null,
              )
            }
          >
            <option value="">{t.nothing}</option>
            <option value="purchase">{t.kinds.purchase}</option>
            <option value="once">{t.kinds.once}</option>
            <option value="monthly">{t.kinds.monthly}</option>
            {loans.length > 0 && <option value="prepay">{t.kinds.prepay}</option>}
          </Select>
        </Field>
        {d && (
          <>
            {d.type === "prepay" && (
              <Field label={t.loan}>
                <Select
                  value={d.loanId ?? ""}
                  onChange={(e) => set({ loanId: e.target.value || null })}
                >
                  {loans.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.name}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            {(d.type === "once" || d.type === "monthly") && (
              <Field label={t.direction}>
                <Select
                  value={d.direction ?? "expense"}
                  onChange={(e) => set({ direction: e.target.value as "expense" | "income" })}
                >
                  <option value="expense">{t.expense}</option>
                  <option value="income">{t.income}</option>
                </Select>
              </Field>
            )}
            <Money label={t.amount} value={d.amount} onChange={(amount) => set({ amount })} />
            <Day label={t.date} value={d.date} onChange={(date) => set({ date })} />
            {(d.type === "purchase" || d.type === "monthly") && (
              <Field label={d.type === "purchase" ? t.instalments : t.howLong}>
                <NumberInput
                  min={1}
                  max={360}
                  value={d.months ?? ""}
                  onChange={(e) =>
                    set({
                      months: e.target.value
                        ? Math.max(1, Math.min(360, Math.round(Number(e.target.value))))
                        : null,
                    })
                  }
                />
              </Field>
            )}
          </>
        )}
      </div>
    </fieldset>
  );
}

/** Published labour-market numbers beside the "loss of income" idea: a reference, with period and source. */
function LaborReference() {
  const presets = useQuery(q.scenarioPresets);
  const rows =
    presets.data?.find((p) => p.shocks.some((s) => s.type === "jobloss"))?.reference ?? [];
  if (!rows.length) return null;
  const l = t.labor;
  return (
    <details className="nav-small">
      <summary>{l.title}</summary>
      <ul>
        {rows.map((r) => (
          <li key={r.label}>
            {r.label}: <b>{r.value}</b>, {r.period},{" "}
            <a href={r.url} target="_blank" rel="noreferrer">
              {r.source}
            </a>
            {r.old ? ` (${l.old})` : ""}. {r.note}
          </li>
        ))}
      </ul>
      <p>{l.note}</p>
    </details>
  );
}
