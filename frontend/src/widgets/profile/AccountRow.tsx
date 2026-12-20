import { accountAnchor, anchorId } from "@/shared/lib/nav-target";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, Check, Pencil, Snowflake, Trash2 } from "lucide-react";
import { api } from "@/shared/api/client";
import type { Account, AccountCurrency, AccountKind, Availability } from "@/shared/api/types";
import { bankName, ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { formatDay } from "@/shared/lib/navigator-live";
import { money, moneyIn } from "@/shared/model/model";
import { KztHint } from "@/shared/ui/common";
import { FormError } from "@/features/forms";
import { confirmed, refreshMoney, useWrite } from "@/shared/ui/hooks";
import type { LiveGoal } from "@/shared/model/types";
import { AccountGoal } from "@/features/goal";
import { CountTopups } from "@/features/plan-edit";
import { AccountEditForm } from "./AccountWays";
import { AccountDeleteDialog } from "@/features/account";
import { IconAction } from "@/shared/ui/IconAction";
import { Select } from "@/shared/ui/select";
import { KINDS, CURRENCIES, availabilityFrom, AvailabilityFields } from "./account-fields";

const t = ru.live.profile;

export function AccountRow({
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
    refreshMoney(qc);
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
          refreshMoney(qc);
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
