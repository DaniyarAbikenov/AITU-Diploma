import { localeOf } from "@/shared/i18n/lang";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { api, q } from "@/shared/api/client";
import type { Account, Transaction, TxKind } from "@/shared/api/types";
import { DialogActions } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { formatDay, txKind } from "@/shared/lib/navigator-live";
import { moneyIn } from "@/shared/model/model";
import { accountLabel } from "@/entities/account";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";
import { KINDS, num, str, FormError, Shell, CategorySelect, AccountSelect, diff } from "./fields";

const c = ru.crud;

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
                    {new Date(h.at).toLocaleString(localeOf())} ·{" "}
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
