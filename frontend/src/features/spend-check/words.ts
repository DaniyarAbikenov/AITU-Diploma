import type { SpendCheck as Check } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { money } from "@/shared/model/model";

const t = ru.spendCheck;

/** The answer in words. Every figure and the verdict are the server's (`GET /money-plan/spend-check`, the limit's own
 * arithmetic); nothing is counted here. */
export function verdictLines(c: Check): string[] {
  if (c.verdict === "yes") {
    return [
      t.limitMoves(money(c.limitBefore), money(c.limitAfter)),
      t.lasts(formatDate(c.until)),
      ...(c.maxToday > c.amount ? [t.maxToday(money(c.maxToday))] : []),
    ];
  }
  const lines =
    c.deficitBefore > 0
      ? [t.alreadyShort(money(c.deficitBefore), money(c.deficitAfter))]
      : [
          c.deficitDate
            ? t.runsOut(formatDate(c.deficitDate), money(c.deficitAfter))
            : t.limitMoves(money(c.limitBefore), money(c.limitAfter)),
        ];
  if (c.maxToday > 0) lines.push(t.maxToday(money(c.maxToday)));
  return lines;
}
