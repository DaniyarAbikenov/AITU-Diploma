import { accountAnchor, anchorId } from "@/lib/nav-target";
import { useState, type KeyboardEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, Check, Pencil, Plus, Snowflake, Trash2 } from "lucide-react";
import { api, q } from "@/api/client";
import type {
  Account,
  AccountCurrency,
  AccountKind,
  Availability,
  ProfilePatch,
} from "@/api/types";
import { updateSession } from "@/lib/auth";
import { devLogsAllowed, devLogsOn, setDevLogs } from "@/lib/calc-log";
import { bankName, ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { formatDay } from "@/lib/navigator-live";
import { money, moneyIn } from "../model";
import { Panel } from "../shared";
import { KztHint, Missing } from "./common";
import { GeneralSection } from "./ProfileGeneral";
import { useUrlParam } from "../url-state";
import { StaffLink } from "./SharingPanel";
import { SecurityPanel } from "./SecurityPanel";
import { InsightSettingsPanel } from "./InsightSettingsPanel";
import { FormError } from "./forms";
import { confirmed, useWrite } from "./hooks";
import type { LiveGoal, LiveProps } from "./types";
import { AccountGoal } from "./AccountGoal";
import { CountTopups, SavingsMasks } from "./SavingsRules";
import { AssetsPanel } from "./AssetsPanel";
import { AccountEditForm, AccountWays } from "./AccountWays";
import { AccountDeleteDialog } from "./AccountDelete";
import { IconAction } from "./IconAction";
import { OrphanOperations } from "./OrphanOperations";
import { BankReportPanel } from "./BankReport";
import { MoneyInput } from "@/components/ui/money-input";
import { CityPicker } from "../CityPicker";
import { DateInput } from "@/components/ui/date-input";
import { Select } from "@/components/ui/select";
import { NumberInput } from "@/components/ui/number-input";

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

const SECTIONS = ["general", "security", "finance"] as const;
type Section = (typeof SECTIONS)[number];

/** The open section lives in ?section=; the old address /navigator?tab=profile#security still opens "Безопасность". */
function useSection(): [Section, (s: Section) => void] {
  const [raw, set] = useUrlParam("section", "general");
  const legacy =
    typeof window !== "undefined" && window.location.hash === "#security" ? "security" : null;
  const value = SECTIONS.find((x) => x === raw) ?? legacy ?? "general";
  return [value, (v) => set(v)];
}

export function LiveProfile(props: LiveProps) {
  const { me } = props;
  const [section, setSection] = useSection();
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    const next = SECTIONS[(SECTIONS.indexOf(section) + step + SECTIONS.length) % SECTIONS.length];
    setSection(next);
    document.getElementById(`profile-tab-${next}`)?.focus();
    e.preventDefault();
  };
  return (
    <>
      <div className="nav-profile-tabs" role="tablist" aria-label={ru.prof.nav} onKeyDown={onKey}>
        {SECTIONS.map((k) => (
          <button
            key={k}
            id={`profile-tab-${k}`}
            role="tab"
            type="button"
            aria-selected={section === k}
            aria-controls="profile-panel"
            tabIndex={section === k ? 0 : -1}
            className="nav-secondary"
            onClick={() => setSection(k)}
          >
            {ru.prof.tabs[k]}
          </button>
        ))}
      </div>
      <div id="profile-panel" role="tabpanel" aria-labelledby={`profile-tab-${section}`}>
        {section === "general" && (
          <>
            <GeneralSection me={me} notify={props.notify} />
            {props.startTour && (
              <Panel title={ru.tour.profileTitle}>
                <button type="button" className="nav-secondary" onClick={props.startTour}>
                  {ru.tour.replay}
                </button>
              </Panel>
            )}
            <StaffLink role={me.role} />
            {devLogsAllowed() && <DevPanel />}
          </>
        )}
        {section === "security" && <SecurityPanel email={me.email} />}
        {section === "finance" && <FinanceSection {...props} />}
      </div>
    </>
  );
}

/** Developer switches (never in a production build): the calculation log on «Откуда это число». */
function DevPanel() {
  const [on, setOn] = useState(devLogsOn);
  return (
    <Panel title={ru.dev.title}>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={on}
          onChange={(e) => {
            setDevLogs(e.target.checked);
            setOn(e.target.checked);
          }}
        />
        {ru.dev.logs}
      </label>
      <p className="nx-meta">{ru.dev.logsHint}</p>
    </Panel>
  );
}

/** Money settings: currency, accounts and cards, what the plan is built from, history of operations. */
function FinanceSection({ accounts, goals, today, notify }: LiveProps) {
  const assetsQ = useQuery(q.assets);
  const goalOf = new Map(goals.flatMap((g) => (g.accountId ? [[g.accountId, g] as const] : [])));
  return (
    <>
      <Panel anchor="accounts" title={t.accountsTitle}>
        {accounts.length ? (
          <div className="nav-live-list">
            {accounts.map((a) => (
              <AccountRow
                key={a.id}
                a={a}
                all={accounts}
                today={today}
                goal={goalOf.get(a.id) ?? null}
                goals={goals}
                notify={notify}
              />
            ))}
          </div>
        ) : (
          <Missing>{t.noAccounts}</Missing>
        )}
        <OrphanOperations accounts={accounts} notify={notify} />
        <AccountWays today={today} notify={notify} />
        <SavingsMasks notify={notify} />
      </Panel>
      <AssetsPanel assets={assetsQ.data ?? []} today={today} notify={notify} />
      <BankReportPanel />
      <InsightSettingsPanel notify={notify} />
    </>
  );
}

function AccountRow({
  a,
  all,
  today,
  goal,
  goals,
  notify,
}: {
  a: Account;
  all: Account[];
  today: string;
  /** the goal linked to this account, if any */
  goal: LiveGoal | null;
  goals: LiveGoal[];
  notify: (m: string) => void;
}) {
  const qc = useQueryClient();
  const goalName = goal?.name;
  const [editAvail, setEditAvail] = useState(false),
    [editName, setEditName] = useState(false),
    [moving, setMoving] = useState(false),
    [removing, setRemoving] = useState(false);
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
  const error = patch.error;
  return (
    <div className="nav-live-row nav-row-split" id={anchorId(accountAnchor(a.id))}>
      <div>
        <strong>
          {bankName(a.bank)} · {a.name}
          {a.numberMask ? ` ${a.numberMask}` : ""}
        </strong>{" "}
        {!a.confirmed && <span className="nav-pill warn">{t.notConfirmed}</span>}
        {a.balanceKnown === false || !a.balanceAsOf ? (
          <p className="nav-small">{t.balanceUnknown}</p>
        ) : (
          <>
            <p className="nav-account-balance">
              <span className="nav-small">{t.balanceLabel}</span>{" "}
              <strong>{moneyIn(a.balance, a.currency)}</strong>
            </p>
            <p className="nav-small">
              {t.balanceFrom(a.balanceSource ?? "manual", formatDay(a.balanceAsOf))}
              {a.currentBalance != null && a.currentBalance !== a.balance
                ? ` · с ручными операциями после этой даты: ${moneyIn(a.currentBalance, a.currency)}`
                : ""}
            </p>
          </>
        )}
        <KztHint a={a} />
        {(a.kind === "savings" || a.kind === "deposit") && (
          <AccountGoal account={a} goal={goal} goals={goals} today={today} notify={notify} />
        )}
        <CountTopups a={a} forGoal={!!goalName} notify={notify} />
        {a.kind === "deposit" && (
          <p className="nav-small">
            {goalName ? ru.savings.depositForGoal : ru.savings.depositFree}
          </p>
        )}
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
        {a.creditLimit != null && (
          <p className="nav-small">
            {ru.dep.rowCredit(
              moneyIn(a.creditLimit, a.currency),
              moneyIn(a.creditDebt ?? 0, a.currency),
            )}
          </p>
        )}
        {a.revaluationKzt != null && a.revaluationKzt !== 0 && (
          <p className="nav-small">{ru.fx.revaluation(money(a.revaluationKzt))}</p>
        )}
      </div>
      <div className="nav-row-fields">
        <label className="nav-field">
          {t.kind}
          <Select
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
          </Select>
        </label>
        <label className="nav-field">
          {ru.fx.currency}
          <Select
            value={a.currency}
            onChange={(e) => patch.mutate({ currency: e.target.value as AccountCurrency })}
            aria-label={`${ru.fx.currency}: ${a.name}`}
          >
            {CURRENCIES.map((c) => (
              <option key={c} value={c}>
                {ru.fx.currencies[c]}
              </option>
            ))}
          </Select>
        </label>
      </div>
      <div className="nav-actions nav-account-actions">
        {!a.confirmed && (
          <IconAction
            icon={Check}
            variant="primary"
            label={ru.accountIcons.confirm}
            tip={
              !a.kind || a.balanceKnown === false
                ? ru.accountIcons.confirmNeeds
                : ru.accountIcons.confirmTip
            }
            disabled={!a.kind || a.balanceKnown === false || patch.isPending}
            onClick={() => patch.mutate({ confirmed: true })}
          />
        )}
        <IconAction
          icon={Pencil}
          label={ru.accountIcons.edit}
          tip={ru.accountIcons.editTip}
          expanded={editName}
          onClick={() => setEditName(!editName)}
        />
        <IconAction
          icon={Snowflake}
          label={ru.accountIcons.availability}
          tip={ru.accountIcons.availabilityTip}
          expanded={editAvail}
          onClick={() => setEditAvail(!editAvail)}
        />
        {all.length > 1 && (
          <IconAction
            icon={ArrowRightLeft}
            label={ru.accountIcons.move}
            tip={ru.accountIcons.moveTip}
            expanded={moving}
            onClick={() => setMoving(!moving)}
          />
        )}
        <IconAction
          icon={Trash2}
          variant="danger"
          label={ru.accountDelete.action}
          tip={ru.accountDelete.actionTip}
          align="end"
          onClick={() => setRemoving(true)}
        />
      </div>
      {all.length > 1 && moving && (
        <MoveOperations a={a} all={all} notify={notify} onDone={() => setMoving(false)} />
      )}
      <AccountDeleteDialog
        account={a}
        accounts={all}
        open={removing}
        onClose={() => setRemoving(false)}
        onDeleted={(m) => {
          for (const k of ["accounts", "resilience", "balance", "transactions"])
            qc.invalidateQueries({ queryKey: [k] });
          notify(m);
        }}
      />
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
        <AccountEditForm
          a={a}
          today={today}
          onDone={() => {
            setEditName(false);
            done();
          }}
        />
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
  onDone,
}: {
  a: Account;
  all: Account[];
  notify: (m: string) => void;
  onDone: () => void;
}) {
  const others = all.filter((x) => x.id !== a.id);
  const [to, setTo] = useState(others[0]?.id ?? "");
  const move = useWrite(
    (target: string) => api.moveOperations(a.id, target),
    () => {
      notify(ru.crud.saved);
      onDone();
    },
  );
  const name = (id: string) => others.find((x) => x.id === id)?.name ?? "";
  return (
    <div className="nav-small">
      <div className="nav-actions">
        <label className="nav-field">
          {ru.imp.moveTo}
          <Select value={to} onChange={(e) => setTo(e.target.value)}>
            {others.map((x) => (
              <option key={x.id} value={x.id}>
                {bankName(x.bank)} · {x.name}
              </option>
            ))}
          </Select>
        </label>
        <IconAction
          icon={Check}
          variant="primary"
          label={ru.accountIcons.moveRun}
          tip={ru.imp.moveTitle}
          disabled={!to || move.isPending}
          onClick={async () =>
            (await confirmed(ru.imp.moveConfirm(a.name, name(to)))) && move.mutate(to)
          }
        />
      </div>
      <FormError error={move.error} />
    </div>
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
        <DateInput name="frozenUntil" defaultValue={a?.frozenUntil ?? ""} />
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
        <NumberInput
          name="interestRate"
          min={0}
          max={100}
          step={0.01}
          defaultValue={a?.interestRate ?? ""}
        />
      </label>
      <label className="nav-field">
        {ru.dep.earlyField}
        <Select name="earlyWithdrawal" defaultValue={a?.earlyWithdrawal ?? ""}>
          {Object.entries(ru.dep.earlyOptions).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
      </label>
    </>
  );
}

export function NewAccount({
  today,
  notify,
  balanceRequired = false,
  alwaysOpen = false,
  onDone,
  onCancel,
}: {
  today: string;
  notify: (m: string) => void;
  /** the balance is what the plan is built from: a form that is the main way in does not let it be skipped */
  balanceRequired?: boolean;
  /** shown as an open form (a card of its own), not behind a button */
  alwaysOpen?: boolean;
  /** called after the account is saved (the cards of the accounts step come back) */
  onDone?: () => void;
  /** a way back without saving; shown instead of «Отмена» of the collapsible form */
  onCancel?: () => void;
}) {
  const qc = useQueryClient();
  const [openState, setOpen] = useState(false);
  const open = openState || alwaysOpen;
  const [formKey, setFormKey] = useState(0);
  const create = useMutation({
    mutationFn: api.createAccount,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["accounts"] });
      qc.invalidateQueries({ queryKey: ["resilience"] });
      qc.invalidateQueries({ queryKey: ["balance"] });
      setOpen(false);
      setFormKey((k) => k + 1); // an always-open form starts empty for the next account
      notify(t.saved);
      onDone?.();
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
      key={formKey}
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
        <Select name="kind" defaultValue="current">
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {ru.accountKind[k]}
            </option>
          ))}
        </Select>
      </label>
      <label className="nav-field">
        {ru.fx.currency}
        <Select name="currency" defaultValue="KZT">
          {CURRENCIES.map((c) => (
            <option key={c} value={c}>
              {ru.fx.currencies[c]}
            </option>
          ))}
        </Select>
      </label>
      <label className="nav-field">
        {ru.fx.amountInAccount}
        <MoneyInput
          name="balance"
          step={0.01}
          required={balanceRequired}
          placeholder={balanceRequired ? undefined : ru.common.unknown}
        />
      </label>
      <label className="nav-field">
        {t.balanceDate}
        <DateInput name="asOf" max={today} defaultValue={today} />
      </label>
      <p className="nav-small">{ru.savings.kindHint}</p>
      <details>
        <summary>{ru.dep.availability}</summary>
        <AvailabilityFields />
      </details>
      <div className="nav-actions">
        <button className="nav-primary" disabled={create.isPending}>
          {ru.common.save}
        </button>
        {(!alwaysOpen || onCancel) && (
          <button
            type="button"
            className="nav-secondary"
            onClick={() => (onCancel ? onCancel() : setOpen(false))}
          >
            {ru.common.cancel}
          </button>
        )}
      </div>
      {create.isError && (
        <p className="nav-error" role="alert">
          {create.error.message}
        </p>
      )}
    </form>
  );
}
