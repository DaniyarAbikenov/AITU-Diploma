import type { Account, Transaction } from "@/api/types";
import { bankName, ru } from "@/i18n/ru";
import { txKind } from "@/lib/navigator-live";
import type { OpRow } from "../screens/OpList";
import { moneyIn } from "../model";

/** Operation rows of the working mode. Own transfers are shown as transfers, never as spending (FR-18). */
export function liveOpRows(
  rows: Transaction[],
  accounts: Account[],
  onPick?: (t: Transaction) => void,
): OpRow[] {
  const acc = new Map(accounts.map((a) => [a.id, a]));
  return rows.map((x) => {
    const kind = txKind(x),
      a = acc.get(x.accountId),
      own = kind === "transfer_own";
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
      sub: `${x.voided ? `${ru.crud.tx.voided} · ` : ""}${ru.txKind[kind]}${source} · ${a ? bankName(a.bank) : "—"}${x.obligationName ? ` · платёж «${x.obligationName}»` : ""}${x.goalName ? ` · ${ru.dep.goalLabel(x.goalName)}` : ""}`,
      amount: `${own ? "" : x.amount > 0 ? "+" : "−"}${moneyIn(Math.abs(x.amount), x.currency)}`,
      positive: x.amount > 0 && !own,
      onClick: onPick ? () => onPick(x) : undefined,
    };
  });
}
