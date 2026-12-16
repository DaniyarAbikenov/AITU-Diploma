import { Check } from "lucide-react";
import type { PathAction, PathAward } from "@/api/types";
import { ru } from "@/i18n/ru";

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
          <li key={a.id} className="nv-task">
            <strong>
              {a.done && <Check size={16} aria-label={t.done} />} {a.label}
            </strong>
            <span className="nav-small">+{a.xp} XP</span>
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

/** The short form on the overview: the day's XP and what is done or still open. */
export function PathTodayTags({ today, xp }: { today: PathAction[]; xp: number }) {
  return (
    <>
      <p className="nav-small">{t.todayXp(xp)}</p>
      <p className="nv-today-tags">
        {today.map((a) => (
          <span key={a.id} className={a.done ? "nav-pill ok" : "nav-pill"}>
            {a.done && "✓ "}
            {a.label}
          </span>
        ))}
      </p>
    </>
  );
}
