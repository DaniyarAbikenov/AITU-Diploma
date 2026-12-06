import { useState } from "react";
import { ru } from "@/i18n/ru";
import { formatDay, formatMonth } from "@/lib/navigator-live";
import { addDays } from "@/lib/safe-to-spend";
import { compact, initialDatesView, money } from "../model";
import { useUrlDatesView } from "../url-state";
import { DayButton } from "../screens/DayButton";
import { DatesScreen, MonthGrid, type CalendarCell } from "../screens/DatesScreen";
import { EventList } from "../screens/PlanScreens";
import { Panel } from "../shared";
import { markNext, monthEvents, overdueEvents } from "./live-events";
import type { LiveProps } from "./types";

/** Days the feed looks ahead, counting today. */
const AHEAD = 30;

export function LiveDates(props: LiveProps) {
  const { obligations, incomes, planned, today, snap, go } = props;
  const [view, setView] = useUrlDatesView(initialDatesView),
    [offset, setOffset] = useState(0);
  const monthAt = (n: number) => {
    const i = +today.slice(0, 4) * 12 + +today.slice(5, 7) - 1 + n;
    return `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}`;
  };
  const month = monthAt(offset);
  const events = markNext(monthEvents(month, props), today);
  const waiting = [...obligations, ...incomes].filter((x) => !x.confirmed && !x.rejected).length;
  const nothing = !obligations.length && !incomes.length && !planned.length;

  const cells: Record<number, CalendarCell[]> = {};
  for (const e of events)
    (cells[+e.date.slice(8)] ??= []).push({
      key: e.key,
      // the cell is narrow: an unlocked deposit is named by its short amount
      name: e.key.startsWith("u")
        ? ru.dep.unlockEvent(compact(snap.unlocks.find((u) => e.date === u.date)!.amount))
        : `${e.pending ? "? " : ""}${e.title}`,
      dim: e.dim,
    });

  const feed = () => {
    if (offset > 0)
      return (
        <section className="nv-block nv-feed" aria-label="Лента событий">
          {events.length ? <EventList events={events} /> : <p>В этом месяце событий нет.</p>}
        </section>
      );
    const last = addDays(today, AHEAD - 1);
    const late = overdueEvents(props);
    const ahead = markNext(
      [...monthEvents(month, props), ...monthEvents(monthAt(1), props)].filter(
        (e) => e.date >= today && e.date <= last,
      ),
      today,
    );
    const here = ahead.filter((e) => e.date.startsWith(month));
    const after = ahead.filter((e) => !e.date.startsWith(month));
    const past = events.filter((e) => e.date < today && !e.overdue);
    return (
      <section className="nv-block nv-feed" aria-label="Лента событий">
        {late.length > 0 && (
          <>
            <h3>Срок прошёл</h3>
            <EventList events={late} />
          </>
        )}
        {late.length > 0 && here.length > 0 && <h3>Впереди</h3>}
        {here.length > 0 && <EventList events={here} />}
        {after.length > 0 && (
          <>
            <h3 className="nv-feed-month">{formatMonth(monthAt(1))}</h3>
            <EventList events={after} />
          </>
        )}
        {!ahead.length && <p>На {AHEAD} дней вперёд событий нет.</p>}
        {past.length > 0 && (
          <details className="nv-past">
            <summary>Прошедшие дни этого месяца: {past.length}</summary>
            <EventList events={past} />
          </details>
        )}
      </section>
    );
  };

  return (
    <DatesScreen
      title={formatMonth(month)}
      prev={offset > 0 ? () => setOffset(offset - 1) : undefined}
      next={offset < 11 ? () => setOffset(offset + 1) : undefined}
      view={view}
      onView={setView}
      hint={`${
        view === "feed" && offset === 0 ? `Сегодня и ${AHEAD} дней вперёд. ` : ""
      }Неподтверждённые помечены и в расчёты не входят, оплаченные приглушены. Повседневные траты здесь не отражены.`}
      feed={feed()}
      grid={
        <MonthGrid
          year={+month.slice(0, 4)}
          month={+month.slice(5, 7)}
          cells={cells}
          pendingDays={events.filter((e) => e.pending).map((e) => +e.date.slice(8))}
          events={events}
          empty={<p>В этом месяце событий нет.</p>}
        />
      }
      below={
        <>
          <section className="nv-block nv-dates-actions">
            <p>
              {nothing
                ? "Здесь пока пусто: добавьте доходы и платежи."
                : waiting
                  ? `Ждут вашего подтверждения: ${waiting}.`
                  : "Суммы и дни берутся из списка платежей и доходов."}
            </p>
            <div className="nav-actions">
              <button className="nav-secondary" onClick={() => go("payments")}>
                Платежи и доходы
              </button>
              <button className="nav-secondary" onClick={() => go("forecast")}>
                Открыть прогноз
              </button>
            </div>
          </section>
          {snap.unlocks.length > 0 && (
            <Panel title={ru.dep.unlockTitle}>
              <p className="nav-small">{ru.dep.unlockHint}</p>
              {snap.unlocks.map((u) => (
                <div className="nav-account" key={u.name + u.date}>
                  <span>
                    <DayButton date={u.date}>{formatDay(u.date)}</DayButton> · {u.name}
                  </span>
                  <strong>{ru.dep.unlockEvent(money(u.amount))}</strong>
                </div>
              ))}
            </Panel>
          )}
        </>
      }
    />
  );
}
