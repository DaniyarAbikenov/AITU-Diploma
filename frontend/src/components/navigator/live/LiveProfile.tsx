import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Plus } from "lucide-react";
import { api, q } from "@/api/client";
import type {
  Account,
  AccountCurrency,
  AccountKind,
  Availability,
  ProfilePatch,
} from "@/api/types";
import { updateSession } from "@/lib/auth";
import { bankName, ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { formatDay } from "@/lib/navigator-live";
import { money, moneyIn } from "../model";
import { Panel } from "../shared";
import { KztHint, Missing } from "./common";
import { PlanBasisPanel } from "./PlanBasis";
import { NeedsPanel, PayoutRulesPanel } from "./MoneyPlan";
import { PrivacyPanel } from "./PrivacyPanel";
import { StaffLink } from "./SharingPanel";
import { SecurityPanel } from "./SecurityPanel";
import { InsightSettingsPanel } from "./InsightSettingsPanel";
import { FormError } from "./forms";
import { confirmed, useWrite } from "./hooks";
import type { LiveProps } from "./types";
import { CountTopups, ForGoals, SavingsMasks } from "./SavingsRules";
import { CategoriesPanel } from "./Categories";
import { AssetsPanel } from "./AssetsPanel";
import { BankReportPanel } from "./BankReport";
import { MoneyInput } from "@/components/ui/money-input";
import { CityPicker } from "../CityPicker";

const t = ru.live.profile;
const KINDS = Object.keys(ru.accountKind) as AccountKind[];
const CURRENCIES: AccountCurrency[] = ["KZT", "USD", "EUR", "RUB"];
const ZONES = [
  "Asia/Almaty",
  "Asia/Aqtobe",
  "Asia/Aqtau",
  "Asia/Oral",
  "Asia/Qyzylorda",
  "Asia/Atyrau",
];
/** Empty input = unknown (null), never 0. */
const opt = (v: FormDataEntryValue | null) =>
  v === null || String(v).trim() === "" ? null : Number(v);

export function LiveProfile({ me, accounts, obligations, today, notify, go }: LiveProps) {
  const qc = useQueryClient();
  const assetsQ = useQuery(q.assets);
  const [city, setCity] = useState(me.city);
  const saveMe = useMutation({
    mutationFn: (p: ProfilePatch) => api.updateMe(p),
    onSuccess: (u) => {
      qc.setQueryData(["me"], u);
      updateSession({ user: { name: u.name, city: u.city } });
      notify(t.saved);
    },
  });
  const hourly = me.plannedIncome != null && me.workHours ? me.plannedIncome / me.workHours : null;
  return (
    <>
      <div className="nav-profile-grid">
        <Panel title={t.planTitle}>
          <form
            className="nav-form"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              saveMe.mutate({
                name: String(f.get("name")).trim(),
                city: String(f.get("city")).trim(),
                timezone: String(f.get("timezone")),
                workHours: opt(f.get("hours")),
              });
            }}
          >
            <label className="nav-field">
              {t.name}
              <input name="name" required maxLength={120} defaultValue={me.name} />
            </label>
            <div className="nav-field">
              {t.city}
              <CityPicker name="city" value={city} onChange={setCity} />
            </div>
            <label className="nav-field">
              {t.timezone}
              <select name="timezone" defaultValue={me.timezone ?? "Asia/Almaty"}>
                {[...new Set([me.timezone ?? "Asia/Almaty", ...ZONES])].map((z) => (
                  <option key={z}>{z}</option>
                ))}
              </select>
            </label>
            <label className="nav-field">
              {t.hours}
              <input
                name="hours"
                type="number"
                min={1}
                max={744}
                step={1}
                placeholder={ru.common.unknown}
                defaultValue={me.workHours ?? ""}
              />
            </label>
            <button className="nav-primary" disabled={saveMe.isPending}>
              {ru.common.save}
            </button>
            {saveMe.isError && (
              <p className="nav-error" role="alert">
                {saveMe.error.message}
              </p>
            )}
          </form>
        </Panel>
        <Panel title={t.hourTitle}>
          <span className="nav-icon">
            <Activity />
          </span>
          {hourly ? (
            <>
              <p className="nav-large">
                {money(hourly)} <span className="nav-small">/ час</span>
              </p>
              <p className="nav-small">
                Покупка за 10 000 ₸ — примерно {(10000 / hourly).toFixed(1).replace(".", ",")} ч.
                работы.
              </p>
            </>
          ) : (
            <Missing>{t.hourEmpty}</Missing>
          )}
        </Panel>
      </div>
      <PlanBasisPanel today={today} notify={notify} go={go} />
      <Panel title={t.accountsTitle}>
        {accounts.length ? (
          <div className="nav-live-list">
            {accounts.map((a) => (
              <AccountRow key={a.id} a={a} all={accounts} today={today} notify={notify} />
            ))}
          </div>
        ) : (
          <Missing>{t.noAccounts}</Missing>
        )}
        <NewAccount today={today} notify={notify} />
        <SavingsMasks notify={notify} />
        <details className="nav-small">
          <summary>{ru.dep.howTitle}</summary>
          <ol>
            {ru.dep.howSteps.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ol>
        </details>
      </Panel>
      <AssetsPanel assets={assetsQ.data ?? []} today={today} notify={notify} />
      <BankReportPanel />
      <CategoriesPanel notify={notify} />
      <NeedsPanel obligations={obligations} notify={notify} />
      <PayoutRulesPanel notify={notify} />
      <InsightSettingsPanel notify={notify} />
      <StaffLink role={me.role} />
      <PrivacyPanel email={me.email} />
      <SecurityPanel />
    </>
  );
}

function AccountRow({
  a,
  all,
  today,
  notify,
}: {
  a: Account;
  all: Account[];
  today: string;
  notify: (m: string) => void;
}) {
  const qc = useQueryClient();
  const [editBalance, setEditBalance] = useState(false),
    [editAvail, setEditAvail] = useState(false),
    [editName, setEditName] = useState(false);
  const done = () => {
    qc.invalidateQueries({ queryKey: ["accounts"] });
    qc.invalidateQueries({ queryKey: ["resilience"] });
    qc.invalidateQueries({ queryKey: ["balance"] });
    notify(t.saved);
  };
  const patch = useMutation({
    mutationFn: (
      p: Partial<Pick<Account, "kind" | "confirmed" | "currency" | "bank" | "name">> & Availability,
    ) => api.updateAccount(a.id, p),
    onSuccess: done,
  });
  const checkpoint = useMutation({
    mutationFn: (cp: { balance: number; asOf: string }) => api.addCheckpoint(a.id, cp),
    onSuccess: () => {
      setEditBalance(false);
      done();
    },
  });
  const error = patch.error ?? checkpoint.error;
  return (
    <div className="nav-live-row">
      <div>
        <strong>
          {bankName(a.bank)} · {a.name}
          {a.numberMask ? ` ${a.numberMask}` : ""}
        </strong>{" "}
        {!a.confirmed && <span className="nav-pill warn">{t.notConfirmed}</span>}
        {a.forGoals && <span className="nav-pill ok">{ru.savings.forGoalsBadge}</span>}
        <p className="nav-small">
          {a.balanceKnown === false || !a.balanceAsOf
            ? t.balanceUnknown
            : `${moneyIn(a.balance, a.currency)} · ${t.balanceFrom(a.balanceSource ?? "manual", formatDay(a.balanceAsOf))}${
                a.currentBalance != null && a.currentBalance !== a.balance
                  ? ` · с ручными операциями после этой даты: ${moneyIn(a.currentBalance, a.currency)}`
                  : ""
              }`}
        </p>
        <KztHint a={a} />
        <ForGoals a={a} notify={notify} />
        <CountTopups a={a} notify={notify} />
        {(a.frozenAmount ?? 0) > 0 && a.frozenUntil && (
          <p className="nav-small">
            {ru.dep.rowFrozen(
              moneyIn(a.frozenAmount!, a.currency),
              formatDate(a.frozenUntil, true),
            )}{" "}
            · {ru.dep.rowAvailable(moneyIn(a.availableBalance ?? 0, a.currency))}
            {a.interestRate != null ? ` · ${a.interestRate}% годовых` : ""}
            {a.earlyWithdrawal
              ? ` · досрочно: ${ru.dep.earlyOptions[a.earlyWithdrawal].toLowerCase()}`
              : ""}
          </p>
        )}
        {a.revaluationKzt != null && a.revaluationKzt !== 0 && (
          <p className="nav-small">{ru.fx.revaluation(money(a.revaluationKzt))}</p>
        )}
      </div>
      <label className="nav-field">
        {t.kind}
        <select
          value={a.kind ?? ""}
          onChange={(e) => patch.mutate({ kind: e.target.value as AccountKind })}
          aria-label={`${t.kind}: ${a.name}`}
        >
          {!a.kind && <option value="">{t.kindRequired}</option>}
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {ru.accountKind[k]}
            </option>
          ))}
        </select>
      </label>
      <label className="nav-field">
        {ru.fx.currency}
        <select
          value={a.currency}
          onChange={(e) => patch.mutate({ currency: e.target.value as AccountCurrency })}
          aria-label={`${ru.fx.currency}: ${a.name}`}
        >
          {CURRENCIES.map((c) => (
            <option key={c} value={c}>
              {ru.fx.currencies[c]}
            </option>
          ))}
        </select>
      </label>
      <div className="nav-actions">
        {!a.confirmed && (
          <button
            className="nav-primary"
            disabled={!a.kind || a.balanceKnown === false || patch.isPending}
            title={!a.kind ? t.kindRequired : undefined}
            onClick={() => patch.mutate({ confirmed: true })}
          >
            {t.confirmAccount}
          </button>
        )}
        <button
          className="nav-secondary"
          onClick={() => setEditName(!editName)}
          aria-expanded={editName}
        >
          {t.editName}
        </button>
        <button className="nav-secondary" onClick={() => setEditBalance(!editBalance)}>
          {t.setBalance}
        </button>
        <button
          className="nav-text-button"
          onClick={() => setEditAvail(!editAvail)}
          aria-expanded={editAvail}
        >
          {ru.dep.availability}
        </button>
      </div>
      {all.length > 1 && <MoveOperations a={a} all={all} notify={notify} />}
      {editAvail && (
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            patch.mutate(availabilityFrom(new FormData(e.currentTarget)), {
              onSuccess: () => setEditAvail(false),
            });
          }}
        >
          <AvailabilityFields a={a} />
          <div className="nav-actions">
            <button className="nav-primary" disabled={patch.isPending}>
              {ru.common.save}
            </button>
            {a.frozenUntil && (
              <button
                type="button"
                className="nav-secondary"
                disabled={patch.isPending}
                onClick={() =>
                  patch.mutate(
                    { frozenUntil: null, frozenAmount: null },
                    { onSuccess: () => setEditAvail(false) },
                  )
                }
              >
                {ru.dep.unfreeze}
              </button>
            )}
          </div>
        </form>
      )}
      {editName && (
        <form
          className="nav-form"
          aria-label={`${t.editName}: ${a.name}`}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            patch.mutate(
              { bank: String(f.get("bank")).trim(), name: String(f.get("name")).trim() },
              { onSuccess: () => setEditName(false) },
            );
          }}
        >
          <label className="nav-field">
            {t.bank}
            <input name="bank" required maxLength={80} defaultValue={a.bank} />
          </label>
          <label className="nav-field">
            {t.accountName}
            <input name="name" required maxLength={120} defaultValue={a.name} />
          </label>
          <button className="nav-primary" disabled={patch.isPending}>
            {ru.common.save}
          </button>
        </form>
      )}
      {editBalance && (
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            checkpoint.mutate({ balance: Number(f.get("balance")), asOf: String(f.get("asOf")) });
          }}
        >
          <label className="nav-field">
            {t.balance}
            <MoneyInput
              name="balance"
             
              step={0.01}
              required
              defaultValue={a.balanceKnown ? a.balance : ""}
            />
          </label>
          <label className="nav-field">
            {t.balanceDate}
            <input name="asOf" type="date" required max={today} defaultValue={today} />
          </label>
          <button className="nav-primary" disabled={checkpoint.isPending}>
            {ru.common.save}
          </button>
        </form>
      )}
      {error && (
        <p className="nav-error" role="alert">
          {error.message}
        </p>
      )}
    </div>
  );
}

/** A statement went to the wrong account: move all its operations (and the statement link) elsewhere. */
function MoveOperations({
  a,
  all,
  notify,
}: {
  a: Account;
  all: Account[];
  notify: (m: string) => void;
}) {
  const others = all.filter((x) => x.id !== a.id);
  const [to, setTo] = useState(others[0]?.id ?? "");
  const move = useWrite(
    (target: string) => api.moveOperations(a.id, target),
    () => notify(ru.crud.saved),
  );
  const name = (id: string) => others.find((x) => x.id === id)?.name ?? "";
  return (
    <details className="nav-small">
      <summary>{ru.imp.moveTitle}</summary>
      <div className="nav-actions">
        <label className="nav-field">
          {ru.imp.moveTo}
          <select value={to} onChange={(e) => setTo(e.target.value)}>
            {others.map((x) => (
              <option key={x.id} value={x.id}>
                {bankName(x.bank)} · {x.name}
              </option>
            ))}
          </select>
        </label>
        <button
          className="nav-secondary"
          disabled={!to || move.isPending}
          onClick={() => confirmed(ru.imp.moveConfirm(a.name, name(to))) && move.mutate(to)}
        >
          {ru.imp.move}
        </button>
      </div>
      <FormError error={move.error} />
    </details>
  );
}

/** Empty fields = not frozen / unknown; an empty blocked amount with a date = the whole balance is frozen. */
function availabilityFrom(f: FormData): Availability {
  const until = String(f.get("frozenUntil") ?? "").trim();
  return {
    frozenUntil: until || null,
    frozenAmount: until ? opt(f.get("frozenAmount")) : null,
    interestRate: opt(f.get("interestRate")),
    earlyWithdrawal: (String(f.get("earlyWithdrawal") ?? "") ||
      null) as Availability["earlyWithdrawal"],
  };
}

function AvailabilityFields({ a }: { a?: Account }) {
  return (
    <>
      <label className="nav-field">
        {ru.dep.frozenUntilField}
        <input name="frozenUntil" type="date" defaultValue={a?.frozenUntil ?? ""} />
      </label>
      <label className="nav-field">
        {ru.dep.frozenAmountField}
        <MoneyInput
          name="frozenAmount"
         
          min={0}
          step={0.01}
          defaultValue={
            a?.frozenUntil && a.frozenAmount != null && a.frozenAmount !== a.currentBalance
              ? a.frozenAmount
              : ""
          }
        />
      </label>
      <label className="nav-field">
        {ru.dep.rate}
        <input
          name="interestRate"
          type="number"
          min={0}
          max={100}
          step={0.01}
          defaultValue={a?.interestRate ?? ""}
        />
      </label>
      <label className="nav-field">
        {ru.dep.earlyField}
        <select name="earlyWithdrawal" defaultValue={a?.earlyWithdrawal ?? ""}>
          {Object.entries(ru.dep.earlyOptions).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}

export function NewAccount({ today, notify }: { today: string; notify: (m: string) => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const create = useMutation({
    mutationFn: api.createAccount,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["accounts"] });
      setOpen(false);
      notify(t.saved);
    },
  });
  if (!open)
    return (
      <button className="nav-secondary" onClick={() => setOpen(true)}>
        <Plus size={16} /> {t.addAccount}
      </button>
    );
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        create.mutate({
          bank: String(f.get("bank")).trim(),
          name: String(f.get("name")).trim(),
          kind: String(f.get("kind")) as AccountKind,
          currency: String(f.get("currency")) as AccountCurrency,
          balance: opt(f.get("balance")),
          balanceAsOf: String(f.get("asOf") || today),
          forGoals: f.get("forGoals") === "on",
          ...availabilityFrom(f),
        });
      }}
    >
      <label className="nav-field">
        {t.bank}
        <input
          name="bank"
          required
          maxLength={80}
          placeholder="Например, Наличные или Kaspi Bank"
        />
      </label>
      <label className="nav-field">
        {t.accountName}
        <input name="name" required maxLength={120} placeholder="Например, Kaspi Депозит" />
      </label>
      <label className="nav-field">
        {t.kind}
        <select name="kind" defaultValue="current">
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {ru.accountKind[k]}
            </option>
          ))}
        </select>
      </label>
      <label className="nav-field">
        {ru.fx.currency}
        <select name="currency" defaultValue="KZT">
          {CURRENCIES.map((c) => (
            <option key={c} value={c}>
              {ru.fx.currencies[c]}
            </option>
          ))}
        </select>
      </label>
      <label className="nav-field">
        {ru.fx.amountInAccount}
        <MoneyInput name="balance" step={0.01} placeholder={ru.common.unknown} />
      </label>
      <label className="nav-field">
        {t.balanceDate}
        <input name="asOf" type="date" max={today} defaultValue={today} />
      </label>
      <label className="nav-checkbox">
        <input name="forGoals" type="checkbox" />
        {ru.savings.forGoals}
      </label>
      <p className="nav-small">{ru.savings.forGoalsHint}</p>
      <details>
        <summary>{ru.dep.availability}</summary>
        <AvailabilityFields />
      </details>
      <div className="nav-actions">
        <button className="nav-primary" disabled={create.isPending}>
          {ru.common.save}
        </button>
        <button type="button" className="nav-secondary" onClick={() => setOpen(false)}>
          {ru.common.cancel}
        </button>
      </div>
      {create.isError && (
        <p className="nav-error" role="alert">
          {create.error.message}
        </p>
      )}
    </form>
  );
}
