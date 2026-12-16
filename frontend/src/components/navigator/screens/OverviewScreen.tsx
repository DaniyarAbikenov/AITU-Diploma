import { anchorId } from "@/lib/nav-target";
import type { ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { money } from "../model";
import { Progress } from "../shared";
import { OpList, type OpRow } from "./OpList";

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

/** One overview for both modes: only the data and its states differ. */
export function OverviewScreen({
  hero,
  attention,
  goals,
  step,
  indicators,
  indicatorsNote,
  recent,
  extra,
}: {
  hero: ReactNode;
  /** Decisions waiting for the user, right under the answer. */
  attention?: ReactNode;
  goals: { rows: GoalRow[]; empty: ReactNode; onAll: () => void };
  step: ReactNode;
  indicators: Indicator[];
  indicatorsNote?: ReactNode;
  recent: { rows?: OpRow[]; empty: ReactNode; onAll: () => void };
  extra?: ReactNode;
}) {
  return (
    <>
      {hero}
      {attention}
      <div className="nv-columns">
        <div className="nv-stack">
          <Block
            anchor="home-goals"
            title="Цели"
            link={{ label: "Все цели", onClick: goals.onAll }}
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
                      <small>из {money(g.target)}</small>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              goals.empty
            )}
          </Block>
          <Block
            anchor="home-operations"
            title="Последние операции"
            link={{ label: "Все", onClick: recent.onAll }}
          >
            {!recent.rows ? (
              <p className="nav-small">Загружаем…</p>
            ) : recent.rows.length ? (
              <OpList rows={recent.rows} />
            ) : (
              recent.empty
            )}
          </Block>
        </div>
        <div className="nv-stack">
          {step}
          <section className="nv-block" aria-label="Показатели" data-tour="indicators">
            <ul className="nv-rows">
              {indicators.map((x) => (
                <li key={x.key} className="nv-indicator" data-tour={`indicator-${x.key}`}>
                  {x.card ?? (
                    <>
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
                    </>
                  )}
                </li>
              ))}
            </ul>
            {indicatorsNote}
          </section>
        </div>
      </div>
      {extra}
    </>
  );
}
