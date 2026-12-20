import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/shared/api/client";
import type { PersonalInflation as Data } from "@/shared/api/types";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { formatPercent } from "@/shared/lib/format";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";

const t = ru.macro;
const TOP = 5;

/** A number with one decimal and a comma: what the person reads is also what is compared. */
const one = (n: number) => (Math.round(n * 10) / 10).toFixed(1).replace(".", ",");
const share = (n: number) => `${Math.round(n * 100)}%`;
const growth = (rate: number) => `${rate >= 0 ? "+" : "−"}${one(Math.abs(rate))}%`;

type Row = Data["contributions"][number];

/** The biggest five by what they add, the others as one line with their average price growth. */
function topRows(rows: Row[]): Row[] {
  if (rows.length <= TOP + 1) return rows;
  const rest = rows.slice(TOP);
  const part = rest.reduce((s, r) => s + r.share, 0);
  const pp = rest.reduce((s, r) => s + r.share * r.rate, 0);
  return [
    ...rows.slice(0, TOP),
    { category: t.rest, categoryId: "rest", share: part, rate: part ? pp / part : 0, pp },
  ];
}

/** Personal inflation by the structure of the user's spending and what each category adds to it (services/macro).
 * It lived in «Цены и курс»; it is about the user's own operations, so it sits under them now (SoT-018). */
export function PersonalInflation({ onSort }: { onSort: () => void }) {
  const pi = useQuery(q.personalInflation);
  const [how, setHow] = useState(false);
  const p = pi.data;
  if (pi.isPending || !p || pi.isError)
    return (
      <Panel title={t.inflationTitle}>
        {pi.isPending ? (
          <p className="nav-small">{ru.common.loading}</p>
        ) : (
          <Missing>{t.empty}</Missing>
        )}
      </Panel>
    );
  const sortButton = (
    <button type="button" className="nav-secondary" onClick={onSort}>
      {t.sortRest}
    </button>
  );
  if (p.personal === null)
    return (
      <Panel title={t.inflationTitle}>
        {p.uncategorizedMinor > 0 ? (
          <>
            <p>{t.unsorted}</p>
            {sortButton}
          </>
        ) : (
          <Missing>{t.empty}</Missing>
        )}
      </Panel>
    );
  const mine = Math.round(p.personal * 1000) / 10,
    country = Math.round(p.official * 1000) / 10,
    diff = Math.round((mine - country) * 10) / 10,
    total = one(mine),
    rows = topRows(p.contributions),
    first = p.contributions[0],
    widest = Math.max(...rows.map((r) => r.pp), 0.1);
  return (
    <>
      <Panel title={t.inflationTitle}>
        <p className="nav-large">
          {t.inflationLine(formatPercent(p.personal, 1), p.coverage < 0.5)}
        </p>
        <p>
          {t.country(
            formatPercent(p.official, 1),
            Math.abs(diff) < 0.1 ? null : one(Math.abs(diff)),
            diff > 0,
          )}
        </p>
        <button type="button" className="nav-text-button" onClick={() => setHow(true)}>
          {t.how}
        </button>
        <div className="nv-coverage-line">
          <span>{t.covered(share(p.coverage))}</span>
          {p.coverage < 1 && sortButton}
        </div>
      </Panel>
      <Panel>
        <details>
          <summary>{t.contributionsTitle}</summary>
          <ul className="nv-inflation-rows">
            {rows.map((r) => (
              <li key={r.categoryId}>
                <span>
                  {t.contribution(r.category, share(r.share), growth(r.rate), one(r.pp), total)}
                </span>
                <i aria-hidden="true">
                  <b style={{ width: `${Math.max((r.pp / widest) * 100, 0)}%` }} />
                </i>
              </li>
            ))}
          </ul>
          <p className="nav-small">{t.contributionsNote}</p>
        </details>
      </Panel>
      <Dialog open={how} onOpenChange={setHow}>
        <DialogContent className="navigator nav-dialog" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{t.how}</DialogTitle>
          </DialogHeader>
          <ol className="nv-how-steps">
            {t.howSteps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
          {first && (
            <p>
              <strong>
                {t.howExample(
                  first.category,
                  share(first.share),
                  `${one(first.rate)}%`,
                  one(first.pp),
                )}
              </strong>
              <br />
              {t.howTotal(formatPercent(p.personal, 1))}
            </p>
          )}
          <p className="nav-small">{t.howSource}</p>
        </DialogContent>
      </Dialog>
    </>
  );
}
