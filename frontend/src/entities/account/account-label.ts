import type { Account } from "@/shared/api/types";
import { bankName, ru } from "@/shared/i18n/ru";

/** What the person calls the account: a deposit is a deposit, everything else with no special name is an ordinary account. */
export const accountTypeLabel = (a: Pick<Account, "kind">) =>
  ru.accountTypeShort[a.kind ?? "current"];

/** How an account is named in choices and in "from → to": bank, name, type («депозит» or «обычный счёт»), currency. */
export const accountLabel = (a: Account) =>
  `${bankName(a.bank)} · ${a.name} · ${accountTypeLabel(a)}${a.currency && a.currency !== "KZT" ? ` (${a.currency})` : ""}`;
