import type { Account, Transaction } from "@/api/types";
import { bankName, ru } from "@/i18n/ru";
import { txKind } from "@/lib/navigator-live";
import type { OpRow } from "../screens/OpList";
import { moneyIn } from "../model";
import { accountLabel } from "./account-label";

/** Operation rows of the working mode. Own transfers are shown as transfers, never as spending (FR-18). */
export function liveOpRows(
  rows: Transaction[],
  accounts: Account[],
  onPick?: (t: Transaction) => void,
): OpRow[] {
  const acc = new Map(accounts.map((a) => [a.id, a]));
  return rows.map((x) => {
    const kind = txKind(x),
      a = x.accountId ? acc.get(x.accountId) : undefined,
      own = kind === "transfer_own";
    const name = a ? bankName(a.bank) : x.accountId === null ? ru.accountDelete.noAccount : "—";
    const other = x.counterAccountId ? acc.get(x.counterAccountId) : undefined;
    // a move between own accounts says where the money left and where it came
    const where = !own
      ? name
      : a && other
        ? x.amount < 0
          ? ru.dep.route(accountLabel(a), accountLabel(other))
          : ru.dep.route(accountLabel(other), accountLabel(a))
        : a
          ? (x.amount < 0 ? ru.dep.fromOnly : ru.dep.toOnly)(accountLabel(a))
          : name;
    const source =
      x.source === "manual"
        ? ` · ${ru.crud.tx.manual}`
        : x.kindSource === "user"
          ? " · тип задан вами"
          : "";
    return {
      id: x.id,
      date: x.date,
      title: x.merchant,
      sub: `${x.voided ? `${ru.crud.tx.voided} · ` : ""}${ru.txKind[kind]}${source} · ${where}${x.obligationName ? ` · платёж «${x.obligationName}»` : ""}${x.goalName ? ` · ${ru.dep.goalLabel(x.goalName)}` : ""}`,
      amount: `${own ? "" : x.amount > 0 ? "+" : "−"}${moneyIn(Math.abs(x.amount), x.currency)}`,
      positive: x.amount > 0 && !own,
      onClick: onPick ? () => onPick(x) : undefined,
    };
  });
}
