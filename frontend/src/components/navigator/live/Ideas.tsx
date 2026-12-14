import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { api, q } from "@/api/client";
import type { IdeaDecision, Loan } from "@/api/types";
import { FanChart } from "@/components/charts";
import { EstimateNote } from "@/components/kit";
import { MoneyInput } from "@/components/ui/money-input";
import { ru } from "@/i18n/ru";
import { formatPercent } from "@/lib/format";
import {
  blank,
  load,
  loanLine,
  ready,
  rows,
  shareLine,
  STORAGE_KEY,
  verdict,
  type IdeaType,
} from "@/lib/ideas";
import { formatDay } from "@/lib/navigator-live";
import { money } from "../model";
import { useOpenDay } from "../screens/day-context";
import { Panel } from "../shared";
import { IconAction } from "./IconAction";
import { DateInput } from "@/components/ui/date-input";
import { Select } from "@/components/ui/select";
import { NumberInput } from "@/components/ui/number-input";

const t = ru.live.ideas;
const fmt = { money, day: formatDay, percent: (v: number) => formatPercent(v) };
const DAYS = [30, 60, 90, 180];

function saved(): IdeaDecision[] {
  try {
    return load(window.localStorage.getItem(STORAGE_KEY));
  } catch {
    return [];
  }
}

/** «Проверить идею»: any number of decisions, together, on the same forecast (services/decisions, SoT-018). */
export function Ideas({ today }: { today: string }) {
  const [list, setList] = useState<IdeaDecision[]>(saved);
  const [days, setDays] = useState(90);
  const loans = useQuery(q.loans);
  const openDay = useOpenDay();
  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
    } catch {
      /* private mode: the list lives until the page closes */
    }
  }, [list]);
  const send = useMemo(() => ready(list), [list]);
  const [key, setKey] = useState(JSON.stringify(send));
  useEffect(() => {
    const timer = setTimeout(() => setKey(JSON.stringify(send)), 400);
    return () => clearTimeout(timer);
  }, [send]);
  const run = useQuery({
    queryKey: ["ideas", days, key],
    queryFn: () => api.ideas(days, JSON.parse(key) as IdeaDecision[]),
    enabled: JSON.parse(key).length > 0,
    placeholderData: (prev) => prev,
  });
  const loanItems = loans.data?.items ?? [];
  const add = (type: IdeaType) => setList((l) => [...l, blank(type, today, loanItems[0]?.id)]);
  const patch = (i: number, p: Partial<IdeaDecision>) =>
    setList((l) => l.map((d, k) => (k === i ? { ...d, ...p } : d)));
  const remove = (i: number) => setList((l) => l.filter((_, k) => k !== i));
  // the server numbers the decisions it got; map them back to the rows of the list
  const sentIndex = (i: number) => send.indexOf(list[i]);
  const r = run.data && send.length ? run.data : null;
  return (
    <Panel
      title={t.title}
      anchor="ideas"
      action={
        <div className="nav-mode-switch" role="group" aria-label={t.horizon}>
          {DAYS.map((n) => (
            <button
              key={n}
              type="button"
              className={days === n ? "active" : ""}
              aria-pressed={days === n}
              onClick={() => setDays(n)}
            >
              {ru.live.forecast.days(n)}
            </button>
          ))}
        </div>
      }
    >
      <p className="nav-small">{t.intro}</p>
      <div className="nav-actions">
        {loanItems.length > 0 && (
          <button type="button" className="nav-secondary" onClick={() => add("prepay")}>
            <Plus size={16} aria-hidden /> {t.add.prepay}
          </button>
        )}
        <button type="button" className="nav-secondary" onClick={() => add("purchase")}>
          <Plus size={16} aria-hidden /> {t.add.purchase}
        </button>
        <button type="button" className="nav-secondary" onClick={() => add("monthly")}>
          <Plus size={16} aria-hidden /> {t.add.monthly}
        </button>
        <button type="button" className="nav-secondary" onClick={() => add("once")}>
          <Plus size={16} aria-hidden /> {t.add.once}
        </button>
      </div>
      {list.length === 0 ? (
        <p className="nav-small">{t.empty}</p>
      ) : (
        <div className="nav-ideas">
          {list.map((d, i) => {
            const k = sentIndex(i);
            const share = r?.each.find((e) => e.index === k);
            const loan = r?.loans.find((l) => l.index === k);
            return (
              <div className={`nav-idea${d.enabled ? "" : " off"}`} key={i}>
                <div className="nav-idea-head">
                  <label className="nav-checkbox">
                    <input
                      type="checkbox"
                      checked={d.enabled}
                      onChange={(e) => patch(i, { enabled: e.target.checked })}
                    />
                    <strong>{t.kind[d.type]}</strong>
                  </label>
                  <IconAction
                    icon={Trash2}
                    label={t.remove}
                    onClick={() => remove(i)}
                    variant="danger"
                    align="end"
                  />
                </div>
                <IdeaFields d={d} loans={loanItems} onChange={(p) => patch(i, p)} />
                {d.enabled && k >= 0 && (
                  <>
                    {loanLine(loan, fmt) && <p className="nav-small">{loanLine(loan, fmt)}</p>}
                    {send.length > 1 && shareLine(share, fmt) && (
                      <p className="nav-small">{shareLine(share, fmt)}</p>
                    )}
                  </>
                )}
              </div>
            );
          })}
        </div>
      )}
      {run.isError && (
        <p className="nav-error" role="alert">
          {run.error.message}
        </p>
      )}
      {r && (
        <div className="nav-ideas-result" style={{ opacity: run.isFetching ? 0.6 : 1 }}>
          <div className="nav-plan-summary">
            <p>{verdict(r, days, fmt).join(" ")}</p>
            {send.length > 1 && <p className="nav-small">{t.notAdditive}</p>}
          </div>
          <table className="nav-ideas-table">
            <thead>
              <tr>
                <th />
                <th>{t.before}</th>
                <th>{t.after}</th>
              </tr>
            </thead>
            <tbody>
              {rows(r, fmt).map((row) => (
                <tr key={row.label}>
                  <th scope="row">{row.label}</th>
                  <td>{row.before}</td>
                  <td className={row.better == null ? "" : row.better ? "better" : "worse"}>
                    {row.after}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <FanChart
            points={r.points}
            compareWith={r.basePoints}
            height={260}
            onDay={openDay}
            dip={r.result.firstNegative}
          />
          <p className="nav-small">{t.legend}</p>
          <EstimateNote asOf={r.as_of} model={r.model_version} />
        </div>
      )}
    </Panel>
  );
}

function IdeaFields({
  d,
  loans,
  onChange,
}: {
  d: IdeaDecision;
  loans: Loan[];
  onChange: (p: Partial<IdeaDecision>) => void;
}) {
  const amount = (
    <label className="nav-field">
      {d.type === "prepay" ? t.prepayAmount : t.amount}
      <MoneyInput
        value={d.amount}
        onValueChange={(v) => onChange({ amount: v === "" ? null : Number(v) })}
      />
    </label>
  );
  const date = (
    <label className="nav-field">
      {d.type === "monthly" ? t.from : t.date}
      <DateInput value={d.date} onValueChange={(v) => v && onChange({ date: v })} />
    </label>
  );
  const months = (label: string) => (
    <label className="nav-field">
      {label}
      <NumberInput
        min={1}
        max={360}
        value={d.months ?? ""}
        onChange={(e) =>
          onChange({
            months:
              e.target.value === ""
                ? null
                : Math.max(1, Math.min(360, Math.round(Number(e.target.value)))),
          })
        }
      />
    </label>
  );
  const name = (
    <label className="nav-field">
      {t.name}
      <input value={d.name} maxLength={80} onChange={(e) => onChange({ name: e.target.value })} />
    </label>
  );
  if (d.type === "prepay")
    return (
      <div className="nav-idea-fields">
        <label className="nav-field">
          {t.loan}
          <Select
            value={d.loanId ?? ""}
            onChange={(e) => onChange({ loanId: e.target.value || null })}
          >
            {loans.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
                {l.debtLeft != null ? ` · ${t.debtLeft(money(l.debtLeft))}` : ` · ${t.noDebt}`}
              </option>
            ))}
          </Select>
        </label>
        {amount}
        {date}
        <label className="nav-field">
          {t.mode}
          <Select
            value={d.mode ?? "term"}
            onChange={(e) => onChange({ mode: e.target.value as "term" | "payment" })}
          >
            <option value="term">{t.modeTerm}</option>
            <option value="payment">{t.modePayment}</option>
          </Select>
        </label>
      </div>
    );
  if (d.type === "purchase")
    return (
      <div className="nav-idea-fields">
        {name}
        {amount}
        {date}
        {months(t.instalments)}
      </div>
    );
  return (
    <div className="nav-idea-fields">
      <label className="nav-field">
        {t.direction}
        <Select
          value={d.direction ?? "expense"}
          onChange={(e) => onChange({ direction: e.target.value as "expense" | "income" })}
        >
          <option value="expense">{d.type === "monthly" ? t.monthlyExpense : t.onceExpense}</option>
          <option value="income">{d.type === "monthly" ? t.monthlyIncome : t.onceIncome}</option>
        </Select>
      </label>
      {name}
      {amount}
      {date}
      {d.type === "monthly" && months(t.howLong)}
    </div>
  );
}
