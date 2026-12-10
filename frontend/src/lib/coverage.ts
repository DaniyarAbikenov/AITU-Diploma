import type { Coverage } from "@/api/types";
import { ru } from "@/i18n/ru";

export type CoverageNote = { accountId: string | null; text: string; warn: boolean };

/**
 * What the statements' coverage tells the user: the holes between statements and quiet stretches of each account,
 * a short history, and for an account without problems one line that it is whole. Warnings first.
 */
export function coverageNotes(c: Coverage, day: (iso: string) => string): CoverageNote[] {
  const t = ru.coverage;
  const warn: CoverageNote[] = [];
  const ok: CoverageNote[] = [];
  for (const a of c.accounts) {
    const name = `${a.bank} · ${a.name}`;
    for (const g of a.gaps)
      warn.push({
        accountId: a.accountId,
        text: t.gap(name, day(g.start), day(g.end), g.days),
        warn: true,
      });
    for (const q of a.quiet)
      warn.push({
        accountId: a.accountId,
        text: t.quiet(name, day(q.start), day(q.end), q.days),
        warn: true,
      });
    if (!a.gaps.length && !a.quiet.length)
      ok.push({
        accountId: a.accountId,
        text: t.whole(name, day(a.coveredFrom), day(a.coveredTo)),
        warn: false,
      });
  }
  if (c.accounts.length && !c.enough)
    warn.push({ accountId: null, text: t.short(c.historyDays, c.needDays), warn: true });
  return [...warn, ...ok];
}
