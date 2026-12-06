import type { Account } from "@/api/types";
import { bankName } from "@/i18n/ru";

/** How an account is named in choices and in "from → to". */
export const accountLabel = (a: Account) =>
  `${bankName(a.bank)} · ${a.name}${a.currency && a.currency !== "KZT" ? ` (${a.currency})` : ""}`;
