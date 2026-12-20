import { useEffect, useState, type ReactNode } from "react";
import { amountLabel } from "@/shared/lib/plan-currency";
import { useQuery } from "@tanstack/react-query";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { RuleEditor } from "./RuleEditor";
import { ruleStateFrom, type RuleState } from "./rule-state";
import { api, q, type ApiError } from "@/shared/api/client";
import type {
  Account,
  Currency,
  Obligation,
  ObligationIn,
  PlannedIn,
  PlannedPayment,
  Transaction,
  TxKind,
} from "@/shared/api/types";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogActions,
} from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { formatDay, txKind } from "@/shared/lib/navigator-live";
import { addDays, todayIn } from "@/shared/lib/safe-to-spend";
import { moneyIn } from "@/shared/model/model";
import { accountLabel } from "@/entities/account/account-label";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput, MonthInput } from "@/shared/ui/date-input";
import { amountsOf, seasonOf } from "@/shared/lib/season";
import { SeasonAmounts } from "./SeasonFields";
import { Select } from "@/shared/ui/select";
import { NumberInput } from "@/shared/ui/number-input";

const c = ru.crud;
const KINDS = Object.keys(ru.txKind) as TxKind[];
const OB_KINDS = Object.keys(ru.obligationKind) as Obligation["kind"][];
const num = (v: FormDataEntryValue | null) =>
  v === null || String(v).trim() === "" ? null : Number(v);
const str = (v: FormDataEntryValue | null) => (v === null ? "" : String(v).trim());

/** After the item is saved: store its rule, or remove the rule it had when the user switched to a fixed amount. */
async function applyRule(
  type: "obligation" | "planned",
  id: string,
  state: RuleState,
  had: boolean,
) {
  if (state.on) await api.setRule(type, id, state.rule);
  else if (had) await api.deleteAmountRule(type, id);
}

export function FormError({ error }: { error: Error | null | undefined | string }) {
  if (!error) return null;
  const debug = typeof error === "string" ? undefined : (error as ApiError).debug;
  return (
    <>
      <p className="nav-error" role="alert">
        {typeof error === "string" ? error : `${error.message}. ${c.networkKeep}`}
      </p>
      {debug && (
        <details className="nav-small">
          <summary>
            {debug.type} · {debug.route ?? ""} · #{debug.id}
          </summary>
          {debug.message && <p className="adm-mono">{debug.message}</p>}
          {debug.stack && <pre className="adm-mono nav-stack">{debug.stack}</pre>}
        </details>
      )}
    </>
  );
}

export function Shell({
  open,
  title,
  hint,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  hint?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent
        className="navigator nav-dialog"
        {...(hint ? {} : { "aria-describedby": undefined })}
      >
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {hint && <DialogDescription>{hint}</DialogDescription>}
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}

const NEW_CATEGORY = "__new";

/** Choosing a category; a missing one can be created right here. Hidden ones are not offered. */
/** The category a payment kind points to: the user's category with that name, else the built-in housing one. */
export function suggestedCategory(kind: string, cats: { id: string; name: string }[]): string {
  const want =
    kind === "rent"
      ? ["жильё", "жилье", "аренда"]
      : kind === "utility"
        ? ["жку", "коммунальные услуги"]
        : null;
  if (!want) return "";
  const hit = cats.find((x) => want.includes(x.name.trim().toLowerCase()));
  return hit?.id ?? (cats.some((x) => x.id === "housing") ? "housing" : "");
}

function CategorySelect({
  value,
  name = "category",
  suggested,
}: {
  value?: string | null;
  name?: string;
  /** Picked for the user until they choose themselves. */
  suggested?: string;
}) {
  const cats = useQuery(q.categories);
  const [picked, setPicked] = useState(value ?? "");
  const [touched, setTouched] = useState(!!value);
  useEffect(() => {
    if (!touched && suggested !== undefined) setPicked(suggested);
  }, [suggested, touched]);
  const [fresh, setFresh] = useState("");
  const add = useWrite(
    (n: string) => api.addCategory(n),
    (made) => {
      setFresh("");
      setTouched(true);
      setPicked(made.id);
    },
  );
  const create = () => {
    if (fresh.trim()) add.mutate(fresh.trim());
  };
  const creating = picked === NEW_CATEGORY;
  return (
    <>
      <label className="nav-field">
        {c.tx.category}
        <Select
          value={picked}
          onChange={(e) => {
            setTouched(true);
            setPicked(e.target.value);
          }}
        >
          <option value="">—</option>
          {(cats.data ?? [])
            .filter((x) => !x.hidden || x.id === value)
            .map((x) => (
              <option key={x.id} value={x.id}>
                {x.name}
              </option>
            ))}
          <option value={NEW_CATEGORY}>{ru.cats.createOption}</option>
        </Select>
      </label>
      <input type="hidden" name={name} value={creating ? "" : picked} />
      {creating && (
        <>
          <label className="nav-field">
            {ru.cats.newName}
            <input
              value={fresh}
              maxLength={80}
              autoFocus
              onChange={(e) => setFresh(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter") return;
                e.preventDefault(); // the outer form is not sent
                create();
              }}
            />
          </label>
          <button
            type="button"
            className="nav-secondary"
            disabled={add.isPending || !fresh.trim()}
            onClick={create}
          >
            {ru.cats.create}
          </button>
          <FormError error={add.error} />
        </>
      )}
    </>
  );
}

function AccountSelect({
  accounts,
  value,
  optional = false,
  label = c.tx.account,
  name = "account",
}: {
  name?: string;
  label?: string;
  accounts: Account[];
  value?: string | null;
  optional?: boolean;
}) {
  return (
    <label className="nav-field">
      {label}
      <Select
        name={name}
        defaultValue={value ?? (optional ? "" : accounts[0]?.id)}
        required={!optional}
      >
        {optional && <option value="">{c.payments.noAccount}</option>}
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>
            {accountLabel(a)}
          </option>
        ))}
      </Select>
    </label>
  );
}

/** Add a manual operation or edit one (manual: directly; imported: as a correction with history). */
export function TxDialog({
  tx,
  open,
  accounts,
  today,
  onClose,
  notify,
  pair,
  onOpenPair,
}: {
  tx: Transaction | null;
  open: boolean;
  accounts: Account[];
  today: string;
  onClose: () => void;
  notify: (m: string) => void;
  /** The other leg of this transfer, when it is known: the card offers to open it. */
  pair?: Transaction | null;
  onOpenPair?: (t: Transaction) => void;
}) {
  const [error, setError] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const done = (msg: string) => () => {
    setError("");
    onClose();
    notify(msg);
  };
  const manual = !tx || tx.source === "manual";
  const [kind, setKind] = useState<TxKind>(tx ? txKind(tx) : "expense");
  const transfer = !tx && kind === "transfer_own";
  // a move between own accounts has two sides and can go to a goal
  const move = kind === "transfer_own" && !tx?.voided;
  const [fromId, setFromId] = useState(accounts[0]?.id ?? "");
  const [toId, setToId] = useState(accounts[1]?.id ?? accounts[0]?.id ?? "");
  // for a saved operation: the account on the other side, when it is not known yet
  const [otherId, setOtherId] = useState("");
  const byId = new Map(accounts.map((a) => [a.id, a]));
  const mine = tx?.accountId ? byId.get(tx.accountId) : undefined;
  const counter = tx?.counterAccountId ? byId.get(tx.counterAccountId) : undefined;
  const incoming = !!tx && tx.amount > 0;
  const other = byId.get(otherId);
  const goals = useQuery(q.goals);
  // one id per opened form: a repeated submit (double click, retry) cannot create a second transfer
  const [requestId] = useState(() => `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
  const save = useWrite(async (f: FormData) => {
    const kind = str(f.get("kind")) as TxKind;
    const abs = Number(f.get("amount"));
    // a transfer keeps its side: editing the incoming one must not turn it into money going out
    const keep = tx && (!manual || kind.startsWith("transfer"));
    const sign = keep ? Math.sign(tx.amount) || -1 : kind.startsWith("income") ? 1 : -1;
    const fields = {
      amount: sign * abs,
      date: str(f.get("date")),
      category: str(f.get("category")) || undefined,
      note: str(f.get("note")) || null,
      ...(f.has("unplannedShown") ? { unplanned: f.get("unplanned") === "on" } : {}),
    };
    if (!tx && kind === "transfer_own") {
      const from = str(f.get("account")),
        to = str(f.get("toAccount"));
      if (from === to) throw new Error(ru.dep.transferSame);
      return api.createTransfer({
        fromAccountId: from,
        toAccountId: to,
        amount: abs,
        toAmount: num(f.get("toAmount")),
        date: fields.date,
        note: fields.note,
        goalId: str(f.get("goal")) || null,
        requestId,
      });
    }
    if (!tx)
      return api.createTx({
        ...fields,
        accountId: str(f.get("account")),
        merchant: str(f.get("merchant")),
        kind,
      });
    const out = await api.updateTx(tx.id, {
      ...fields,
      ...(manual ? { merchant: str(f.get("merchant")), accountId: str(f.get("account")) } : {}),
    });
    const rule = f.get("rule") === "on";
    let typed = kind !== txKind(tx) || rule ? await api.setTxKind(tx.id, kind, rule) : out;
    const otherAccount = str(f.get("otherAccount"));
    if (otherAccount) {
      const legs = await api.pairTransfer({
        transactionId: tx.id,
        accountId: otherAccount,
        amount: num(f.get("otherAmount")),
        createMissing: f.get("createMissing") === "on",
      });
      typed = legs.find((x) => x.id === tx.id) ?? typed;
    }
    const goal = f.get("goal");
    if (goal !== null && String(goal) !== (tx.goalId ?? ""))
      return api.setTxGoal(tx.id, String(goal) || null);
    return typed;
  }, done(c.saved));
  const remove = useWrite((id: string) => api.deleteTx(id), done(c.deleted));
  const voiding = useWrite(
    (v: { id: string; voided: boolean }) => api.voidTx(v.id, v.voided),
    done(c.saved),
  );
  const history = useQuery({ ...q.txHistory(tx?.id ?? ""), enabled: !!tx && showHistory });
  const busy = save.isPending || remove.isPending || voiding.isPending;
  return (
    <Shell
      open={open}
      title={tx ? c.tx.editTitle : c.tx.addTitle}
      hint={tx ? (manual ? c.tx.hintManual : c.tx.hintImport) : c.tx.futureHint}
      onClose={onClose}
    >
      {!accounts.length ? (
        <p className="nav-warning">{c.tx.accountRequired}</p>
      ) : (
        <form
          className="nav-form"
          key={tx?.id ?? "new"}
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            if (!(Number(f.get("amount")) > 0)) return setError(c.tx.amountZero);
            setError("");
            save.mutate(f);
          }}
        >
          {tx?.original && (
            <p className="nav-small">
              {c.tx.original(moneyIn(tx.original.amount, tx.currency), formatDay(tx.original.date))}
            </p>
          )}
          <label className="nav-field">
            {ru.live.transactions.kind}
            <Select name="kind" value={kind} onChange={(e) => setKind(e.target.value as TxKind)}>
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {ru.txKind[k]}
                </option>
              ))}
            </Select>
          </label>
          <label className="nav-field">
            {ru.fx.amountInAccount}
            <MoneyInput
              name="amount"

              min={1}
              step={1}
              required
              inputMode="numeric"
              defaultValue={tx ? Math.abs(tx.amount) : ""}
            />
          </label>
          <label className="nav-field">
            {c.tx.date}
            <DateInput name="date" required max={today} defaultValue={tx?.date ?? today} />
          </label>
          {transfer && (
            <>
              <label className="nav-field">
                {ru.dep.transferFrom}
                <Select
                  name="account"
                  required
                  value={fromId}
                  onChange={(e) => {
                    const next = e.target.value;
                    // the two sides stay different: choosing the target as the source swaps them
                    if (next === toId) setToId(fromId);
                    setFromId(next);
                  }}
                >
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {accountLabel(a)}
                    </option>
                  ))}
                </Select>
              </label>
            </>
          )}
          {!transfer && manual && (
            <AccountSelect
              accounts={accounts}
              value={tx?.accountId}
              label={move ? (incoming ? ru.dep.transferTo : ru.dep.transferFrom) : undefined}
            />
          )}
          {move && tx && mine && counter && (
            <p>
              {incoming
                ? ru.dep.routeText(accountLabel(counter), accountLabel(mine))
                : ru.dep.routeText(accountLabel(mine), accountLabel(counter))}
            </p>
          )}
          {tx && pair && onOpenPair && (
            <div className="nav-actions">
              <p className="nav-small">
                {ru.live.transactions.pair}: {pair.date} · {pair.merchant} ·{" "}
                {moneyIn(Math.abs(pair.amount), pair.currency)}
                {pair.accountId && byId.get(pair.accountId)
                  ? ` · ${accountLabel(byId.get(pair.accountId)!)}`
                  : ""}
              </p>
              <button type="button" className="nav-secondary" onClick={() => onOpenPair(pair)}>
                {ru.live.transactions.pairOpenButton}
              </button>
            </div>
          )}
          {move && tx && !tx.transferGroup && (
            <>
              {!manual && mine && (
                <p className="nav-small">
                  {(incoming ? ru.dep.toOnly : ru.dep.fromOnly)(accountLabel(mine))}
                </p>
              )}
              <label className="nav-field">
                {incoming ? ru.dep.transferFrom : ru.dep.transferTo}
                <Select
                  name="otherAccount"
                  value={otherId}
                  onChange={(e) => setOtherId(e.target.value)}
                >
                  <option value="">{ru.dep.otherUnset}</option>
                  {accounts
                    .filter((a) => a.id !== tx.accountId)
                    .map((a) => (
                      <option key={a.id} value={a.id}>
                        {accountLabel(a)}
                      </option>
                    ))}
                </Select>
              </label>
              {other && mine && other.currency !== mine.currency && (
                <label className="nav-field">
                  {ru.dep.otherAmount}
                  <MoneyInput
                    name="otherAmount"
                    min={0.01}
                    step={0.01}
                    placeholder={ru.dep.byRate}
                  />
                  <span className="nav-small">{ru.dep.byRateHint}</span>
                </label>
              )}
              {other && (
                <label className="nav-checkbox">
                  <input type="checkbox" name="createMissing" />
                  {ru.dep.createMissing}
                </label>
              )}
            </>
          )}
          {transfer && (
            <>
              <label className="nav-field">
                {ru.dep.transferTo}
                <Select
                  name="toAccount"
                  required
                  value={toId}
                  onChange={(e) => setToId(e.target.value)}
                >
                  {accounts
                    .filter((a) => a.id !== fromId)
                    .map((a) => (
                      <option key={a.id} value={a.id}>
                        {accountLabel(a)}
                      </option>
                    ))}
                </Select>
              </label>
              <label className="nav-field">
                {ru.dep.transferToAmount}
                <MoneyInput
                  name="toAmount"

                  min={0.01}
                  step={0.01}
                  placeholder={ru.dep.byRate}
                />
              </label>
            </>
          )}
          {move && !!goals.data?.length && (
            <label className="nav-field">
              {ru.dep.transferGoal}
              <Select name="goal" key={tx?.goalId ?? "none"} defaultValue={tx?.goalId ?? ""}>
                <option value="">{ru.dep.noGoal}</option>
                {goals.data.map((g) => (
                  <option key={g.id} value={g.id} disabled={!!g.linked && g.id !== tx?.goalId}>
                    {g.linked ? ru.live.goals.optionLinked(g.name, g.accountName ?? "") : g.name}
                  </option>
                ))}
              </Select>
            </label>
          )}
          {transfer ? null : manual ? (
            <label className="nav-field">
              {c.tx.description}
              <input
                name="merchant"
                required
                maxLength={200}
                defaultValue={tx?.merchant ?? ""}
                placeholder={c.tx.descriptionHint}
              />
            </label>
          ) : (
            <p>
              <strong>{tx!.merchant}</strong>
            </p>
          )}
          {!transfer && <CategorySelect value={tx?.categoryId} />}
          <label className="nav-field">
            {c.tx.note}
            <input name="note" maxLength={200} defaultValue={tx?.note ?? ""} />
          </label>
          {kind === "expense" && (
            <label className="nav-checkbox">
              <input type="hidden" name="unplannedShown" value="1" />
              <input type="checkbox" name="unplanned" defaultChecked={!!tx?.unplanned} />
              {c.tx.unplanned}
            </label>
          )}
          {tx && (
            <label className="nav-checkbox">
              <input type="checkbox" name="rule" />
              {ru.live.transactions.saveRule(tx.merchant)}
            </label>
          )}
          <DialogActions>
            <button className="nav-primary" disabled={busy}>
              {ru.common.save}
            </button>
            {tx && manual && (
              <button
                type="button"
                className="nav-secondary nav-danger"
                disabled={busy}
                onClick={async () =>
                  (await confirmed(c.tx.deleteConfirm(tx.merchant))) && remove.mutate(tx.id)
                }
              >
                {c.tx.delete}
              </button>
            )}
            {tx && !manual && (
              <button
                type="button"
                className="nav-secondary"
                disabled={busy}
                onClick={async () =>
                  (tx.voided || (await confirmed(c.tx.voidConfirm(tx.merchant)))) &&
                  voiding.mutate({ id: tx.id, voided: !tx.voided })
                }
              >
                {tx.voided ? c.tx.restore : c.tx.void}
              </button>
            )}
            {tx && (
              <button
                type="button"
                className="nav-text-button"
                onClick={() => setShowHistory(!showHistory)}
              >
                {c.tx.history}
              </button>
            )}
            <FormError error={error || save.error || remove.error || voiding.error} />
          </DialogActions>
          {showHistory && (
            <div className="nav-live-list">
              {(history.data ?? []).length === 0 ? (
                <p className="nav-small">
                  {history.isPending ? ru.common.loading : c.tx.historyEmpty}
                </p>
              ) : (
                history.data!.map((h, i) => (
                  <p key={i} className="nav-small">
                    {new Date(h.at).toLocaleString("ru-RU")} ·{" "}
                    {c.tx.historyAction[h.action] ?? h.action}
                    {h.before && h.after ? `: ${diff(h.before, h.after)}` : ""}
                  </p>
                ))
              )}
            </div>
          )}
        </form>
      )}
    </Shell>
  );
}

function diff(a: Record<string, unknown>, b: Record<string, unknown>) {
  return Object.keys(b)
    .filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k]))
    .map((k) => `${k}: ${a[k] ?? "—"} → ${b[k] ?? "—"}`)
    .join(", ");
}

function CurrencySelect({ value, onChange }: { value: Currency; onChange: (c: Currency) => void }) {
  return (
    <label className="nav-field">
      {ru.scenarios.currency}
      <Select name="currency" value={value} onChange={(e) => onChange(e.target.value as Currency)}>
        {(["KZT", "USD", "EUR", "RUB"] as const).map((code) => (
          <option key={code} value={code}>
            {ru.scenarios.currencyName[code]}
          </option>
        ))}
      </Select>
    </label>
  );
}

/** A regular monthly payment, or (on create) a one-off / yearly mandatory item stored as a planned item. */
export function ObligationDialog(props: Parameters<typeof ObligationDialogBody>[0]) {
  // the form state (kind, parts, rule) belongs to one opening: mounting it afresh each time keeps a new payment empty
  return props.value ? (
    <ObligationDialogBody key={props.value === "new" ? "new" : props.value.id} {...props} />
  ) : null;
}

function ObligationDialogBody({
  value,
  onClose,
  notify,
}: {
  value: Obligation | "new" | null;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const p = c.payments;
  const current = value && value !== "new" ? value : null;
  const [period, setPeriod] = useState<"monthly" | "once" | "yearly">("monthly");
  const [rule, setRule] = useState<RuleState>(() => ruleStateFrom(current?.rule));
  const usual = current?.stepAmount ?? current?.amount;
  const [amount, setAmount] = useState(usual == null ? "" : String(usual));
  const [season, setSeason] = useState<string[] | null>(() =>
    current?.season ? amountsOf(current.season, usual ?? 0) : null,
  );
  const [kind, setKind] = useState<Obligation["kind"]>(current?.kind ?? "rent");
  const loan = kind === "credit" || kind === "installment";
  const debt = loan || kind === "private"; // what is left to give back is known
  const [currency, setCurrency] = useState<Currency>(current?.currency ?? "KZT");
  const step = currency === "KZT" ? 1 : ("any" as const);
  const [parts, setParts] = useState<{ name: string; amount: string }[]>(() =>
    (current?.subItems ?? []).map((i) => ({ name: i.name, amount: String(i.amount) })),
  );
  const cats = useQuery(q.categories);
  const obs = useQuery(q.obligations);
  const pls = useQuery(q.planned);
  const save = useWrite(
    async (f: FormData): Promise<unknown> => {
      if (!rule.on && current?.rule && !(await confirmed(ru.rules.removeConfirm)))
        throw new Error(ru.common.cancel);
      const category = str(f.get("category")) || null;
      if (!current && period !== "monthly") {
        const item: PlannedIn = {
          name: str(f.get("name")),
          direction: "expense",
          amount: Number(f.get("amount")),
          currency,
          dueOn: str(f.get("dueOn")),
          repeat: period,
          mandatory: true,
          movable: false,
          category,
        };
        const created = await api.addPlanned(item);
        await applyRule("planned", created.id, rule, false);
        return created;
      }
      const items =
        kind === "utility"
          ? parts
              .filter((i) => i.name.trim() && Number(i.amount) > 0)
              .map((i) => ({ name: i.name.trim(), amount: Number(i.amount) }))
          : [];
      const o: ObligationIn = {
        name: str(f.get("name")),
        kind,
        amount: items.length ? items.reduce((a, i) => a + i.amount, 0) : Number(f.get("amount")),
        subItems: items,
        dayOfMonth: Number(f.get("day")),
        payUntil: num(f.get("payUntil")),
        currency,
        startsAt: str(f.get("startsAt")) || null,
        endsAt: str(f.get("endsAt")) || null,
        category,
        debtLeft: debt ? num(f.get("debtLeft")) : null,
        // the day the debt was true: sent only when typed, a changed debt without it is true today (services/loans)
        ...(debt && str(f.get("debtLeftOn")) ? { debtLeftOn: str(f.get("debtLeftOn")) } : {}),
        principal: kind === "credit" || kind === "installment" ? num(f.get("principal")) : null,
        interestRate: kind === "credit" ? num(f.get("interestRate")) : null,
        lateFee: kind === "credit" || kind === "installment" ? num(f.get("lateFee")) : null,
        limitLevel: kind === "private" ? null : num(f.get("limitLevel")),
        lateRateDay: kind === "credit" || kind === "installment" ? num(f.get("lateRateDay")) : null,
      };
      if (kind !== "savings" && kind !== "private" && !loan) {
        const base = items.length || !current || rule.on ? o.amount : (usual ?? 0);
        o.season = season ? seasonOf(season, base) : null;
        if (o.season?.some((m) => m > 5)) throw new Error(ru.season.tooBig);
      }
      // the amount of a saved payment is changed from a month ("Изменить сумму"); here only a rule sets its fallback
      const { amount: typed, ...rest } = o;
      const saved = current
        ? await api.updateObligation(
            current.id,
            f.get("amount") === null ? rest : { ...rest, amount: typed },
          )
        : await api.addObligation(o);
      await applyRule("obligation", saved.id, rule, !!current?.rule);
      return saved;
    },
    () => {
      onClose();
      notify(c.saved);
    },
  );
  const monthly = !!current || period === "monthly";
  const total = parts.reduce((a, i) => a + (Number(i.amount) > 0 ? Number(i.amount) : 0), 0);
  return (
    <Shell
      open={!!value}
      title={current ? p.editObligation : p.add}
      hint={p.dayHint}
      onClose={onClose}
    >
      <form
        className="nav-form"
        key={current?.id ?? "new"}
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        {!current && (
          <label className="nav-field">
            {p.periodicity}
            <Select value={period} onChange={(e) => setPeriod(e.target.value as typeof period)}>
              <option value="monthly">{p.monthly}</option>
              <option value="once">{p.once}</option>
              <option value="yearly">{p.yearly}</option>
            </Select>
          </label>
        )}
        <label className="nav-field">
          {p.name}
          <input name="name" required maxLength={200} defaultValue={current?.name ?? ""} />
        </label>
        {monthly && kind === "utility" && (
          <fieldset className="nav-field">
            <legend>{p.subItems}</legend>
            {parts.map((it, i) => (
              <div className="nav-actions" key={i}>
                <input
                  aria-label={p.subItemName}
                  placeholder={p.subItemName}
                  maxLength={120}
                  value={it.name}
                  onChange={(e) =>
                    setParts(parts.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))
                  }
                />
                <MoneyInput
                  aria-label={amountLabel(p.subItemAmount, currency)}
                  placeholder={amountLabel(p.subItemAmount, currency)}
                  min={1}
                  step={step}
                  value={it.amount}
                  onValueChange={(v) =>
                    setParts(parts.map((x, j) => (j === i ? { ...x, amount: v } : x)))
                  }
                />
                <button
                  type="button"
                  className="nav-text-button"
                  onClick={() => setParts(parts.filter((_, j) => j !== i))}
                >
                  {p.removeSubItem}
                </button>
              </div>
            ))}
            <button
              type="button"
              className="nav-secondary"
              onClick={() => setParts([...parts, { name: "", amount: "" }])}
            >
              {p.addSubItem}
            </button>
            {total > 0 && <p className="nav-small">{p.subItemsTotal(moneyIn(total, currency))}</p>}
          </fieldset>
        )}
        {kind === "utility" && total > 0 && monthly ? null : current && !rule.on ? (
          <p className="nav-small">{ru.obChange.editAmountHint}</p>
        ) : (
          <label className="nav-field">
            {amountLabel(rule.on ? ru.rules.fallback : c.tx.amount, currency)}
            <MoneyInput
              name="amount"

              min={1}
              step={step}
              required
              value={amount}
              onValueChange={setAmount}
            />
          </label>
        )}
        <CurrencySelect value={currency} onChange={setCurrency} />
        {monthly ? (
          <>
            <label className="nav-field">
              {p.kind}
              <Select
                name="kind"
                value={kind}
                onChange={(e) => setKind(e.target.value as Obligation["kind"])}
              >
                {/* a top-up of savings comes only from a deposit's statement: it is tied to that account */}
                {OB_KINDS.filter((k) => k !== "savings" || kind === "savings").map((k) => (
                  <option key={k} value={k}>
                    {ru.obligationKind[k]}
                  </option>
                ))}
              </Select>
            </label>
            <label className="nav-field">
              {p.day}
              <NumberInput
                name="day"
                min={1}
                max={31}
                required
                defaultValue={current?.dayOfMonth ?? ""}
              />
            </label>
            <label className="nav-field">
              {p.payUntil}
              <NumberInput
                name="payUntil"
                min={1}
                max={31}
                defaultValue={current?.payUntil ?? ""}
              />
            </label>
            <p className="nav-small">{p.payUntilHint}</p>
            <label className="nav-field">
              {ru.obChange.startsAt}
              <MonthInput
                name="startsAt"
                defaultValue={current ? (current.startsAt ?? "") : todayIn().slice(0, 7)}
              />
            </label>
            <label className="nav-field">
              {p.endsAt}
              <MonthInput name="endsAt" defaultValue={current?.endsAt ?? ""} />
            </label>
            {kind !== "savings" && kind !== "private" && !loan && (
              <SeasonAmounts
                value={season}
                base={total > 0 && kind === "utility" ? total : Number(amount) || 0}
                onChange={setSeason}
              />
            )}
            {kind === "private" && <p className="nav-small">{p.privateHint}</p>}
            {debt && (
              <label className="nav-field">
                {amountLabel(p.debtLeft, currency)}
                <MoneyInput
                  name="debtLeft"

                  min={0}
                  step={step}
                  defaultValue={current?.debtLeft ?? ""}
                />
              </label>
            )}
            {debt && (
              <label className="nav-field">
                {p.debtLeftOn}
                <DateInput name="debtLeftOn" max={todayIn()} />
                {current?.debtLeftOn && (
                  <span className="nav-small">
                    {kind === "private"
                      ? formatDay(current.debtLeftOn)
                      : p.debtLeftOnNow(current.debtLeftOn)}
                  </span>
                )}
              </label>
            )}
            {(kind === "credit" || kind === "installment") && (
              <label className="nav-field">
                {amountLabel(p.principal, currency)}
                <MoneyInput
                  name="principal"
                  min={0}
                  step={step}
                  defaultValue={current?.principal ?? ""}
                />
              </label>
            )}
            {(kind === "credit" || kind === "installment") && (
              <>
                <label className="nav-field">
                  {amountLabel(p.lateFee, currency)}
                  <MoneyInput
                    name="lateFee"
                    min={0}
                    step={step}
                    defaultValue={current?.lateFee ?? ""}
                  />
                </label>
                <label className="nav-field">
                  {p.lateRateDay}
                  <NumberInput
                    name="lateRateDay"
                    min={0}
                    max={100}
                    step="any"
                    defaultValue={current?.lateRateDay ?? ""}
                  />
                </label>
              </>
            )}
            {kind === "credit" && (
              <label className="nav-field">
                {p.interestRate}
                <NumberInput
                  name="interestRate"
                  min={0}
                  max={300}
                  step="any"
                  defaultValue={current?.interestRate ?? ""}
                />
              </label>
            )}
            {kind !== "private" && kind !== "savings" && (
              <label className="nav-field">
                {p.limitLevel}
                <Select name="limitLevel" defaultValue={String(current?.limitLevel ?? "")}>
                  {["", "1", "2", "3", "4", "5"].map((k) => (
                    <option key={k} value={k}>
                      {p.limitLevels[k]}
                    </option>
                  ))}
                </Select>
              </label>
            )}
          </>
        ) : (
          <label className="nav-field">
            {p.dueOn}
            <DateInput name="dueOn" required />
          </label>
        )}
        <CategorySelect
          value={current?.categoryId}
          suggested={suggestedCategory(kind, cats.data ?? [])}
        />
        <RuleEditor
          value={rule}
          onChange={setRule}
          self={current ? `ob_${current.id}` : undefined}
          obligations={obs.data}
          planned={pls.data}
        />
        <DialogActions>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <FormError error={save.error} />
        </DialogActions>
      </form>
    </Shell>
  );
}

export function PlannedDialog({
  value,
  accounts,
  onClose,
  notify,
}: {
  value: PlannedPayment | "new" | null;
  accounts: Account[];
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const p = c.payments;
  const current = value && value !== "new" ? value : null;
  const [error, setError] = useState("");
  const [rule, setRule] = useState<RuleState>(() => ruleStateFrom(current?.rule));
  const [picked, setCurrency] = useState<Currency | null>(null);
  const currency = picked ?? current?.currency ?? "KZT";
  const close = () => {
    setCurrency(null);
    onClose();
  };
  const obs = useQuery(q.obligations);
  const pls = useQuery(q.planned);
  const save = useWrite(
    async (item: PlannedIn) => {
      if (!rule.on && current?.rule && !(await confirmed(ru.rules.removeConfirm)))
        throw new Error(ru.common.cancel);
      const saved = current
        ? await api.updatePlanned(current.id, item)
        : await api.addPlanned(item);
      await applyRule("planned", saved.id, rule, !!current?.rule);
      return saved;
    },
    () => {
      close();
      notify(c.saved);
    },
  );
  return (
    <Shell
      open={!!value}
      title={current ? p.editPlanned : p.addPlanned}
      hint={p.plannedHint}
      onClose={close}
    >
      <form
        className="nav-form"
        key={current?.id ?? "new"}
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const item: PlannedIn = {
            name: str(f.get("name")),
            direction: str(f.get("direction")) as PlannedIn["direction"],
            amount: Number(f.get("amount")),
            currency,
            dueOn: str(f.get("dueOn")),
            dueTo: str(f.get("dueTo")) || null,
            repeat: str(f.get("repeat")) as PlannedIn["repeat"],
            category: str(f.get("category")) || null,
            accountId: str(f.get("account")) || null,
            mandatory: f.get("mandatory") === "on",
            movable: f.get("movable") === "on",
            reservedAccountId: str(f.get("reservedAccount")) || null,
            reserved: str(f.get("reserved")) ? Number(f.get("reserved")) : null,
          };
          if (item.dueTo && item.dueTo < item.dueOn)
            return setError("Конец интервала раньше начала.");
          setError("");
          save.mutate(item);
        }}
      >
        <label className="nav-field">
          {p.name}
          <input name="name" required maxLength={200} defaultValue={current?.name ?? ""} />
        </label>
        <label className="nav-field">
          {p.direction}
          <Select name="direction" defaultValue={current?.direction ?? "expense"}>
            <option value="expense">{c.tx.expense}</option>
            <option value="income">{c.tx.income}</option>
          </Select>
        </label>
        <label className="nav-field">
          {amountLabel(rule.on ? ru.rules.fallback : c.tx.amount, currency)}
          <MoneyInput
            name="amount"

            min={1}
            step={currency === "KZT" ? 1 : "any"}
            required
            defaultValue={current?.baseAmount ?? current?.amount ?? ""}
          />
        </label>
        <CurrencySelect value={currency} onChange={setCurrency} />
        <label className="nav-field">
          {p.dueOn}
          <DateInput name="dueOn" required defaultValue={current?.dueOn ?? ""} />
        </label>
        <label className="nav-field">
          {p.dueTo}
          <DateInput name="dueTo" defaultValue={current?.dueTo ?? ""} />
        </label>
        <label className="nav-field">
          {p.periodicity}
          <Select name="repeat" defaultValue={current?.repeat ?? "once"}>
            <option value="once">{p.once}</option>
            <option value="yearly">{p.yearly}</option>
          </Select>
        </label>
        <CategorySelect value={current?.categoryId} />
        <AccountSelect accounts={accounts} value={current?.accountId ?? ""} optional />
        <RuleEditor
          value={rule}
          onChange={setRule}
          self={current ? `pl_${current.id}` : undefined}
          obligations={obs.data}
          planned={pls.data}
        />
        <AccountSelect
          accounts={accounts.filter((a) => a.kind === "savings" || a.kind === "deposit")}
          name="reservedAccount"
          label={p.reservedAccount}
          value={current?.reservedAccountId ?? ""}
          optional
        />
        <label className="nav-field">
          {p.reserved}
          <MoneyInput name="reserved" min={1} defaultValue={current?.reserved ?? ""} />
        </label>
        <p className="nav-small">{p.reservedHint}</p>
        <label className="nav-checkbox">
          <input type="checkbox" name="mandatory" defaultChecked={current?.mandatory ?? true} />
          {p.mandatory}
        </label>
        <label className="nav-checkbox">
          <input type="checkbox" name="movable" defaultChecked={current?.movable ?? false} />
          {p.movable}
        </label>
        <DialogActions>
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <FormError error={error || save.error} />
        </DialogActions>
      </form>
    </Shell>
  );
}

export function SettleDialog({
  item,
  accounts,
  today,
  onClose,
  notify,
}: {
  item: PlannedPayment | null;
  accounts: Account[];
  today: string;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const p = c.payments;
  const [mode, setMode] = useState<"new" | "link">("new");
  const from = item ? addDays(item.dueOn < today ? item.dueOn : today, -45) : today;
  const candidates = useQuery({ ...q.transactionsFor({ from, to: today }), enabled: !!item });
  const used = new Set(item?.settlements.map((s) => s.transactionId));
  const list = (candidates.data ?? []).filter(
    (t) =>
      !t.voided && !used.has(t.id) && (item?.direction === "income" ? t.amount > 0 : t.amount < 0),
  );
  const save = useWrite(
    (f: FormData) =>
      api.settlePlanned(item!.id, {
        amount: Number(f.get("amount")) || undefined,
        ...(mode === "link"
          ? { transactionId: str(f.get("tx")) }
          : { accountId: str(f.get("account")) || undefined, date: str(f.get("date")) }),
      }),
    () => {
      onClose();
      notify(c.saved);
    },
  );
  return (
    <Shell
      open={!!item}
      title={item ? p.payTitle(item.name) : ""}
      hint={p.payHint}
      onClose={onClose}
    >
      {item && (
        <form
          className="nav-form"
          key={item.id}
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(new FormData(e.currentTarget));
          }}
        >
          <p className="nav-small">{p.left(moneyIn(item.left, item.currency))}</p>
          <label className="nav-field">
            {amountLabel(p.payAmount, item.currency)}
            <MoneyInput
              name="amount"

              min={1}
              max={item.left}
              step={item.currency && item.currency !== "KZT" ? "any" : 1}
              required
              defaultValue={item.left}
            />
          </label>
          <div className="nav-mode-switch" role="group">
            {(["new", "link"] as const).map((m) => (
              <button
                key={m}
                type="button"
                className={mode === m ? "active" : ""}
                aria-pressed={mode === m}
                onClick={() => setMode(m)}
              >
                {m === "new" ? p.payNew : p.payLink}
              </button>
            ))}
          </div>
          {mode === "new" ? (
            <>
              <AccountSelect accounts={accounts} value={item.accountId} />
              <label className="nav-field">
                {c.tx.date}
                <DateInput name="date" required max={today} defaultValue={today} />
              </label>
            </>
          ) : list.length ? (
            <label className="nav-field">
              {p.payLink}
              <Select name="tx" required>
                {list.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.date} · {t.merchant} · {moneyIn(Math.abs(t.amount), t.currency)}
                  </option>
                ))}
              </Select>
            </label>
          ) : (
            <p className="nav-small">
              {candidates.isPending ? ru.common.loading : p.payNoCandidates}
            </p>
          )}
          <DialogActions>
            <button
              className="nav-primary"
              disabled={save.isPending || (mode === "link" && !list.length)}
            >
              {ru.common.save}
            </button>
            <FormError error={save.error} />
          </DialogActions>
        </form>
      )}
    </Shell>
  );
}
