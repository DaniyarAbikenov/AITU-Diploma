import { anchorId } from "@/shared/lib/nav-target";
import type { ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { money } from "@/shared/model/model";
import { Progress } from "@/shared/ui/shared";
import { ru } from "@/shared/i18n/ru";
import { OpList, type OpRow } from "@/entities/operation";

export type GoalRow = {
  id: string;
  name: string;
  saved: number;
  target: number;
  /** The saved amount as a figure that explains itself; the plain text when absent. */
  savedNode?: ReactNode;
};
export type Indicator = {
  key: string;
  label: string;
  value?: ReactNode;
  hint?: ReactNode;
  /** Opens the explanation or the screen behind the figure. */
  action?: { label: string; onClick: () => void };
  details?: { summary: string; content: ReactNode };
  /** A card of its own instead of the label and value line. */
  card?: ReactNode;
};

function Block({
  title,
  link,
  children,
  anchor,
}: {
  title: string;
  anchor?: string;
  link?: { label: string; onClick: () => void };
  children: ReactNode;
}) {
  return (
    <section className="nv-block" id={anchor ? anchorId(anchor) : undefined}>
      <div className="nv-block-head">
        <h2>{title}</h2>
        {link && (
          <button className="nv-link" onClick={link.onClick}>
            {link.label} <ChevronRight size={15} />
          </button>
        )}
      </div>
      {children}
    </section>
  );
}

/** One overview for both modes: only the data and its states differ. On a wide screen the answer stands next to
 * the reserve and the next step, under them small cards; on a phone it is one column in the same order. */
export function OverviewScreen({
  hero,
  before,
  attention,
  outlook,
  aside,
  goals,
  step,
  indicators,
  indicatorsNote,
  recent,
  glance,
  extra,
}: {
  hero: ReactNode;
  /** Banners that stand above the answer (an out-of-date balance, a payout to split). */
  before?: ReactNode;
  /** The banner under the answer (the month's summary). */
  attention?: ReactNode;
  /** The first block of the column next to the answer: the date of a gap, its chance, the debt load, «Что если». */
  outlook?: ReactNode;
  /** The column next to the answer: what to do now, a spend check. */
  aside?: ReactNode;
  /** Absent: the section is closed. */
  goals?: { rows: GoalRow[]; empty: ReactNode; onAll: () => void };
  step: ReactNode;
  indicators: Indicator[];
  indicatorsNote?: ReactNode;
  recent?: { rows?: OpRow[]; empty: ReactNode; onAll: () => void };
  /** Small cards in the row with the goals. */
  glance?: ReactNode;
  extra?: ReactNode;
}) {
  // an indicator with a card of its own stands beside the answer; the plain figures stay in one list below
  const cards = indicators.filter((x) => x.card);
  const rest = indicators.filter((x) => !x.card);
  return (
    <>
      {before}
      <div className="nv-home-top">
        <div className="nv-home-hero" id={anchorId("home-limit")}>
          {hero}
        </div>
        <div className="nv-home-side">
          {outlook}
          {aside}
          {cards.map((x) => (
            <section
              key={x.key}
              className="nv-block"
              aria-label={x.label}
              data-tour={`indicator-${x.key}`}
              id={anchorId(`home-${x.key}`)}
            >
              {x.card}
            </section>
          ))}
        </div>
      </div>
      {attention}
      <div className="nv-home-cards">
        {glance}
        {goals && (
          <Block
            anchor="home-goals"
            title={ru.overviewCards.goals}
            link={{ label: ru.overviewCards.allGoals, onClick: goals.onAll }}
          >
            {goals.rows.length ? (
              <ul className="nv-rows">
                {goals.rows.map((g) => (
                  <li key={g.id} className="nv-goal">
                    <div>
                      <strong>{g.name}</strong>
                      <Progress value={(g.saved / g.target) * 100} label={g.name} />
                    </div>
                    <div className="nv-end">
                      <strong>{g.savedNode ?? money(g.saved)}</strong>
                      <small>{ru.overviewCards.of(money(g.target))}</small>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              goals.empty
            )}
          </Block>
        )}
        {step}
      </div>
      <div className="nv-columns">
        {recent && (
          <Block
            anchor="home-operations"
            title={ru.overviewCards.recent}
            link={{ label: ru.overviewCards.all, onClick: recent.onAll }}
          >
            {!recent.rows ? (
              <p className="nav-small">{ru.overviewCards.loading}</p>
            ) : recent.rows.length ? (
              <OpList rows={recent.rows} dated={false} dateInSub />
            ) : (
              recent.empty
            )}
          </Block>
        )}
        <section
          className="nv-block"
          aria-label={ru.designV2.indicators}
          data-tour="indicators"
          id={anchorId("home-indicators")}
        >
          <h2>{ru.designV2.indicators}</h2>
          <ul className="nv-rows">
            {rest.map((x) => (
              <li key={x.key} className="nv-indicator" data-tour={`indicator-${x.key}`}>
                <div className="nv-indicator-line">
                  <span>{x.label}</span>
                  {x.value && <strong>{x.value}</strong>}
                </div>
                {x.hint && <div className="nv-hint">{x.hint}</div>}
                {x.details && (
                  <details>
                    <summary>{x.details.summary}</summary>
                    {x.details.content}
                  </details>
                )}
                {x.action && (
                  <button className="nv-link" onClick={x.action.onClick}>
                    {x.action.label} <ChevronRight size={15} />
                  </button>
                )}
              </li>
            ))}
          </ul>
          {indicatorsNote}
        </section>
      </div>
      {extra}
    </>
  );
}
