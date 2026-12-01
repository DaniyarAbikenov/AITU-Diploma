import { Check } from "lucide-react";
import { Progress } from "../shared";
import { Companion } from "./Companion";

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
  unavailable,
  done,
  tasks,
  companion,
  pending,
  animations,
}: {
  level?: { number: number; xp: number; of: number };
  /** Why there is no progress to show in this mode. */
  unavailable?: string;
  done: string[];
  tasks: PathTask[];
  companion: boolean;
  pending?: boolean;
  animations?: { on: boolean; set: (on: boolean) => void };
}) {
  const current = tasks.find((t) => !t.done);
  const rest = tasks.filter((t) => t !== current);
  return (
    <>
      <section className="nv-hero nv-path" aria-labelledby="nv-path-title">
        <div className="nv-path-head">
          <div>
            <h2 id="nv-path-title">{level ? `Уровень ${level.number}` : "Станции вашего пути"}</h2>
            {level ? (
              <>
                <p>
                  {level.xp} из {level.of} XP до следующего уровня
                </p>
                <Progress value={(level.xp / level.of) * 100} label="Ваш опыт" />
              </>
            ) : (
              <p>{unavailable}</p>
            )}
          </div>
          {companion && <Companion size={128} />}
        </div>
        <ol className="nv-stations" aria-label="Станции">
          {STATIONS.map((s, i) => {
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
                  {passed ? "Пройдена" : here ? "Сейчас" : "Впереди"}
                </small>
              </li>
            );
          })}
        </ol>
      </section>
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
                <h2>Все станции пройдены</h2>
                <p>Задания выполнены. XP начисляется за каждое только один раз.</p>
              </>
            )}
          </section>
          <section className="nv-block" aria-label="Остальные задания">
            <ul className="nv-rows">
              {rest.map((t) => (
                <li key={t.id} className="nv-task">
                  <div>
                    <strong>{t.title}</strong>
                    <p className="nv-hint">
                      {t.done ? "Выполнено" : t.text} · +{t.xp} XP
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
      {tasks.length > 0 && (
        <p className="nv-hint">
          XP начисляется один раз за задание. Отметки не создают доход и не подтверждают отмену
          подписок в банке. Без стриков и штрафов — в своём темпе.
        </p>
      )}
      {animations && (
        <section className="nv-block nv-effects" aria-labelledby="nv-effects-title">
          <h2 id="nv-effects-title">Эффекты</h2>
          <label>
            <input
              type="checkbox"
              checked={animations.on}
              onChange={(e) => animations.set(e.target.checked)}
            />
            Мягкие анимации реакций
          </label>
          <p className="nv-hint">
            Если в системе включено уменьшение движения, реакции остаются неподвижными.
          </p>
        </section>
      )}
    </>
  );
}
