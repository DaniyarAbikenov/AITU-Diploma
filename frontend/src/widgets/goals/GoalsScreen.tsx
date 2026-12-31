import { ru } from "@/shared/i18n/ru";
import { anchorId, objectAnchor } from "@/shared/lib/nav-target";
import type { ReactNode } from "react";
import { money } from "@/shared/model/model";
import { Progress } from "@/shared/ui/shared";

export type GoalItem = {
  id: string;
  name: string;
  saved: number;
  target: number;
  note?: string;
  /** The user's own «зачем» of the goal (working mode). */
  why?: ReactNode;
  /** The saved amount as a link to "Откуда это число" (working mode); plain money otherwise. */
  savedNode?: ReactNode;
  /** Monthly payment, term and whatever else is known about the pace. */
  lines: ReactNode[];
  /** Shown under the progress bar, not folded into «Подробнее» (store promotions on the goal's subject). */
  extra?: ReactNode;
  actions?: ReactNode;
};

export function GoalsScreen({
  summary,
  actions,
  goals,
  empty,
  below,
  animate = false,
}: {
  summary: string;
  actions: ReactNode;
  goals: GoalItem[];
  empty: ReactNode;
  below?: ReactNode;
  /** Lets the bar of a topped-up goal grow instead of jumping. */
  animate?: boolean;
}) {
  return (
    <>
      <div className="nv-toolbar">
        <p>{summary}</p>
        <div className="nav-actions">{actions}</div>
      </div>
      <section
        className={`nv-block ${animate ? "nv-grow" : ""}`}
        aria-label={ru.rest.goals.list}
        id={anchorId("goals-list")}
      >
        {goals.length ? (
          <ul className="nv-rows">
            {goals.map((g) => {
              const percent = g.target > 0 ? (g.saved / g.target) * 100 : 0;
              return (
                <li key={g.id} className="nv-goal-row" id={anchorId(objectAnchor("goal", g.id))}>
                  <div className="nv-goal-top">
                    <div>
                      <h2>{g.name}</h2>
                      <small>{g.note ?? ru.rest.goals.saved(Math.round(percent))}</small>
                      {g.why && <p className="nv-goal-why">{g.why}</p>}
                    </div>
                    <p className="nv-end">
                      <strong>{g.savedNode ?? money(g.saved)}</strong>
                      <small>{ru.rest.goals.of(money(g.target))}</small>
                    </p>
                  </div>
                  <Progress value={percent} label={g.name} />
                  <div className="nv-goal-foot">
                    <div>
                      {g.lines.slice(0, 1).map((line, i) => (
                        <div key={i} className="nv-hint">
                          {line}
                        </div>
                      ))}
                      {g.lines.length > 1 && (
                        <details className="nv-goal-more">
                          <summary>{ru.rest.goals.more}</summary>
                          {g.lines.slice(1).map((line, i) => (
                            <div key={i} className="nv-hint">
                              {line}
                            </div>
                          ))}
                        </details>
                      )}
                    </div>
                    {g.extra}
                    {g.actions}
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          empty
        )}
      </section>
      {below}
    </>
  );
}
