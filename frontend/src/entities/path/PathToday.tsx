import { Check } from "lucide-react";
import type { PathAction, PathAward } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";

const t = ru.path;
export type Today = { today: PathAction[]; xp: number; cap: number; yesterday: PathAward[] };

/** «Сегодня» on the path: what can be done today and what already counted. Rewards only: nothing is taken away. */
export function PathToday({ today, xp, cap, yesterday }: Today) {
  return (
    <section className="nv-block" aria-labelledby="nv-today-title">
      <div className="nv-block-head">
        <h2 id="nv-today-title">{t.today}</h2>
        <span className="nav-tag">{t.ofCap(xp, cap)}</span>
      </div>
      <ul className="nv-rows">
        {today.map((a) => (
          <li key={a.id} className={`nv-task nv-today-row${a.done ? " done" : ""}`}>
            <span className="nv-today-mark">
              {a.done ? <Check size={14} aria-label={t.done} /> : null}
            </span>
            <strong>{a.label}</strong>
            <span className="nv-today-xp">+{a.xp} XP</span>
          </li>
        ))}
      </ul>
      {yesterday.length > 0 && (
        <p className="nv-hint">
          {t.yesterday}: {yesterday.map((a) => `${a.label} +${a.xp}`).join(", ")}
        </p>
      )}
    </section>
  );
}

/** The short form on the overview: one quiet line, the list itself lives in «Мой путь». */
export function PathTodayTags({ today, xp }: { today: PathAction[]; xp: number }) {
  const done = today.filter((a) => a.done).length;
  return (
    <p className="nav-small" data-xp-target>
      {t.todayLine(xp, done, today.length)}
    </p>
  );
}
