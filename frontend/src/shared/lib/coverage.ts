import type { Coverage } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";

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

export type CoverageKind = "covered" | "gap" | "quiet" | "after";
export type CoverageSegment = { start: string; end: string; days: number; kind: CoverageKind };
export type CoverageRow = { accountId: string; name: string; segments: CoverageSegment[] };

const DAY_MS = 86_400_000;
const toDay = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) / DAY_MS;
const toIso = (d: number) => new Date(d * DAY_MS).toISOString().slice(0, 10);

/**
 * The chart of «Покрытие выписками»: each account's days from its first statement to today, cut into what the
 * statements cover, the holes between them, quiet stretches inside them and the days after the newest one.
 * The server's spans are the source (services/coverage.py); here they are only laid along the days.
 */
export function coverageRows(c: Coverage, today: string): CoverageRow[] {
  return c.accounts.map((a) => {
    const from = toDay(a.coveredFrom),
      to = toDay(a.coveredTo);
    const holes = [
      ...a.gaps.map((g) => ({ s: toDay(g.start), e: toDay(g.end), kind: "gap" as const })),
      ...a.quiet.map((q) => ({ s: toDay(q.start), e: toDay(q.end), kind: "quiet" as const })),
    ]
      .filter((h) => h.e >= h.s)
      .sort((x, y) => x.s - y.s);
    const segments: CoverageSegment[] = [];
    const push = (s: number, e: number, kind: CoverageKind) => {
      if (e < s) return;
      const last = segments[segments.length - 1];
      if (last && last.kind === kind && toDay(last.end) + 1 >= s) {
        last.end = toIso(Math.max(e, toDay(last.end)));
        last.days = toDay(last.end) - toDay(last.start) + 1;
        return;
      }
      segments.push({ start: toIso(s), end: toIso(e), days: e - s + 1, kind });
    };
    let at = from;
    for (const h of holes) {
      const s = Math.max(h.s, at);
      if (h.e < s) continue;
      push(at, s - 1, "covered");
      push(s, Math.min(h.e, to), h.kind);
      at = Math.min(h.e, to) + 1;
    }
    push(at, to, "covered");
    const now = toDay(today);
    if (now - to > 1) push(to + 1, now, "after");
    return { accountId: a.accountId, name: `${a.bank} · ${a.name}`, segments };
  });
}
