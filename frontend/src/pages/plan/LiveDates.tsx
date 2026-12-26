import { useState } from "react";
import { ru } from "@/shared/i18n/ru";
import { formatDay, formatMonth } from "@/shared/lib/navigator-live";
import { addDays } from "@/shared/lib/safe-to-spend";
import { compact, initialDatesView, money } from "@/shared/model/model";
import { useUrlDatesView } from "@/shared/routing/url-state";
import { useRowCancel } from "@/features/plan-edit";
import { DayButton } from "@/entities/day";
import { DatesScreen, MonthGrid, type CalendarCell } from "@/widgets/dates";
import { EventList } from "@/entities/plan";
import { Panel } from "@/shared/ui/shared";
import { markNext, monthEvents, overdueEvents } from "@/entities/plan";
import type { LiveProps } from "@/shared/model/types";

/** Days the feed looks ahead, counting today. */
const AHEAD = 30;

export function LiveDates(props: LiveProps) {
  const { obligations, incomes, planned, today, snap, go } = props;
  const cancel = useRowCancel(props.notify);
  const cancelRow = (e: { cancelId?: string }) => e.cancelId && cancel.planned(e.cancelId);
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
          {events.length ? (
            <EventList onCancel={cancelRow} events={events} />
          ) : (
            <p>В этом месяце событий нет.</p>
          )}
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
            <EventList onCancel={cancelRow} events={late} />
          </>
        )}
        {late.length > 0 && here.length > 0 && <h3>Впереди</h3>}
        {here.length > 0 && <EventList onCancel={cancelRow} events={here} />}
        {after.length > 0 && (
          <>
            <h3 className="nv-feed-month">{formatMonth(monthAt(1))}</h3>
            <EventList onCancel={cancelRow} events={after} />
          </>
        )}
        {!ahead.length && <p>На {AHEAD} дней вперёд событий нет.</p>}
        {past.length > 0 && (
          <details className="nv-past">
            <summary>Прошедшие дни этого месяца: {past.length}</summary>
            <EventList onCancel={cancelRow} events={past} />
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
        view === "feed" && offset === 0 ? `${AHEAD} дней вперёд, ` : ""
      }без повседневных трат`.replace(/^б/, "Б")}
      feed={feed()}
      grid={
        <MonthGrid
          year={+month.slice(0, 4)}
          month={+month.slice(5, 7)}
          cells={cells}
          pendingDays={events.filter((e) => e.pending).map((e) => +e.date.slice(8))}
          events={events}
          onCancel={cancelRow}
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
