import { ru } from "@/shared/i18n/ru";
import type { CSSProperties } from "react";
import { Check } from "lucide-react";
import { Progress } from "@/shared/ui/shared";
import { Companion, type Mood } from "@/entities/path";
import { PathToday, type Today } from "@/entities/path";

export type Station = { id: string; label: string; skill: string };
export type PathTask = {
  id: string;
  title: string;
  text: string;
  xp: number;
  done: boolean;
  action: string;
  onAction: () => void;
};

/** The four stations of the path, one per task, in a fixed order; tasks may be done in any order. */
export const STATIONS: Station[] = [
  { id: "plan", label: "План", skill: "Планирование" },
  { id: "subscriptions", label: "Подписки", skill: "Осознанные расходы" },
  { id: "reserve", label: "Резерв", skill: "Финансовый резерв" },
  { id: "lesson", label: "Урок", skill: "Финансовые знания" },
];

export function PathScreen({
  level,
  total,
  done,
  tasks,
  stations = STATIONS,
  companion,
  mood = "neutral",
  note = true,
  pending,
  animations,
  companionToggle,
  today,
}: {
  level: { number: number; xp: number; of: number };
  /** All XP so far, shown next to the level when the server keeps it. */
  total?: number;
  stations?: Station[];
  mood?: Mood;
  /** The reminder under the tasks (demo only: the working mode keeps such words in the FAQ). */
  note?: boolean;
  done: string[];
  tasks: PathTask[];
  companion: boolean;
  pending?: boolean;
  animations?: { on: boolean; set: (on: boolean) => void };
  companionToggle?: { on: boolean; set: (on: boolean) => void };
  /** Daily actions (working mode only). */
  today?: Today;
}) {
  const current = tasks.find((t) => !t.done);
  const rest = tasks.filter((t) => t !== current);
  return (
    <>
      <section className="nv-hero nv-path" aria-labelledby="nv-path-title">
        <div className="nv-path-head">
          <div>
            <h2 id="nv-path-title">
              {ru.rest.path.level(level.number)}
              {total !== undefined && <span className="nav-tag nv-total">{total} XP</span>}
            </h2>
            <p>{ru.rest.path.xpLeft(level.xp, level.of)}</p>
            <div data-xp-target>
              <Progress value={(level.xp / level.of) * 100} label={ru.rest.path.yourXp} />
            </div>
          </div>
          {companion && <Companion size={128} mood={mood} animated={animations?.on ?? true} />}
        </div>
        <ol
          className="nv-stations"
          aria-label={ru.rest.path.stations}
          style={{ "--nv-stations-n": stations.length } as CSSProperties}
        >
          {stations.map((s, i) => {
            const passed = done.includes(s.id),
              here = current?.id === s.id;
            return (
              <li
                key={s.id}
                className={passed ? "done" : here ? "current" : undefined}
                aria-current={here ? "step" : undefined}
              >
                <span className="nv-station-mark" aria-hidden="true">
                  {passed ? <Check size={18} /> : i + 1}
                </span>
                <strong>{s.label}</strong>
                <small>{s.skill}</small>
                <small className={here ? "nv-station-state" : "sr-only"}>
                  {passed ? ru.rest.path.passed : here ? ru.rest.path.now : ru.rest.path.ahead}
                </small>
              </li>
            );
          })}
        </ol>
      </section>
      {today && <PathToday {...today} />}
      {tasks.length > 0 && (
        <div className="nv-columns">
          <section className="nv-block">
            {current ? (
              <>
                <div className="nv-block-head">
                  <h2>{current.title}</h2>
                  <span className="nav-tag">+{current.xp} XP</span>
                </div>
                <p>{current.text}</p>
                <button
                  className="nav-primary nv-task-action"
                  disabled={pending}
                  onClick={current.onAction}
                >
                  {current.action}
                </button>
              </>
            ) : (
              <>
                <h2>{ru.rest.path.allDone}</h2>
                <p>{ru.rest.path.allDoneText}</p>
              </>
            )}
          </section>
          <section className="nv-block" aria-label={ru.rest.path.others}>
            <ul className="nv-rows">
              {rest.map((t) => (
                <li key={t.id} className="nv-task">
                  <div>
                    <strong>{t.title}</strong>
                    <p className="nv-hint">
                      {t.done ? ru.rest.path.done : t.text} · +{t.xp} XP
                    </p>
                  </div>
                  {!t.done && (
                    <button className="nav-secondary" disabled={pending} onClick={t.onAction}>
                      {t.action}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
      {tasks.length > 0 && note && <p className="nv-hint">{ru.rest.path.note}</p>}
      {(animations || companionToggle) && (
        <section className="nv-block nv-effects" aria-labelledby="nv-effects-title">
          <h2 id="nv-effects-title">
            {companionToggle ? ru.rest.path.companion : ru.rest.path.effects}
          </h2>
          {companionToggle && (
            <label>
              <input
                type="checkbox"
                checked={companionToggle.on}
                onChange={(e) => companionToggle.set(e.target.checked)}
              />
              {ru.rest.path.showCompanion}
            </label>
          )}
          {animations && (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={animations.on}
                  onChange={(e) => animations.set(e.target.checked)}
                />
                {ru.rest.path.softAnim}
              </label>
              {!companionToggle && <p className="nv-hint">{ru.rest.path.reducedMotion}</p>}
            </>
          )}
        </section>
      )}
    </>
  );
}
