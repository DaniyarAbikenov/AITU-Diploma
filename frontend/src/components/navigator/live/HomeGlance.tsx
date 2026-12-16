/** Two small cards of the overview: the week of everyday spending against the limit, and what comes next. */
import { ArrowDownLeft, ArrowUpRight, ChevronRight, Lock } from "lucide-react";
import type { MoneyPlan } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatDayShort } from "@/lib/format";
import { addDays } from "@/lib/safe-to-spend";
import { money } from "../model";
import { Missing } from "./common";
import { monthEvents, type EventData } from "./live-events";

const t = ru.live.home.glance;
const WEEKDAYS = ["вс", "пн", "вт", "ср", "чт", "пт", "сб"];
const weekday = (iso: string) => WEEKDAYS[new Date(iso + "T00:00:00").getDay()];

/** The bars are scaled to the limit: one huge day is cut at the top instead of flattening the rest. */
export function HomeWeek({
  week,
  limit,
  asOf,
}: {
  week: NonNullable<MoneyPlan["week"]>;
  limit: number | null;
  asOf: string;
}) {
  const total = week.reduce((a, d) => a + d.amount, 0);
  const most = Math.max(...week.map((d) => d.amount), 1);
  const top = limit ? Math.min(Math.max(most, limit * 1.25), limit * 3) : most;
  const height = (v: number) => `${Math.min(100, (v / top) * 100)}%`;
  const last = week[week.length - 1].date;
  const over = limit ? week.filter((d) => d.amount > limit).length : 0;
  return (
    <section className="nv-block nv-week">
      <div className="nv-block-head">
        <h2>{last === asOf ? t.week : t.weekTo(formatDayShort(last))}</h2>
        <strong>{money(total)}</strong>
      </div>
      <div
        className="nv-bars"
        role="img"
        aria-label={week.map((d) => `${formatDayShort(d.date)}: ${money(d.amount)}`).join(", ")}
      >
        <div className="nv-bars-plot">
          {week.map((d) => (
            <span key={d.date} title={`${formatDayShort(d.date)}: ${money(d.amount)}`}>
              <i
                className={limit && d.amount > limit ? "over" : undefined}
                style={{ height: height(d.amount) }}
              />
            </span>
          ))}
          {!!limit && <b style={{ bottom: height(limit) }} />}
        </div>
        <div className="nv-bars-days" aria-hidden="true">
          {week.map((d) => (
            <span key={d.date}>{weekday(d.date)}</span>
          ))}
        </div>
      </div>
      {!!limit && (
        <p className="nav-small">
          {t.limit(money(limit))}
          {over > 0 && ` · ${t.over(over)}`}
        </p>
      )}
    </section>
  );
}

/** The next dated payments and incomes. `shown`: dates of the incomes the hero's line already draws. */
export function HomeUpcoming({
  data,
  shown,
  onAll,
  onAdd,
}: {
  data: EventData;
  shown: string[];
  onAll: () => void;
  onAdd: () => void;
}) {
  const month = data.today.slice(0, 7);
  const next = addDays(`${month}-28`, 7).slice(0, 7);
  const rows = [...monthEvents(month, data), ...monthEvents(next, data)]
    .filter((e) => e.date >= data.today && !e.dim && !(e.positive && shown.includes(e.date)))
    .slice(0, 5);
  return (
    <section className="nv-block nv-upcoming">
      <div className="nv-block-head">
        <h2>{t.upcoming}</h2>
        <button className="nv-link" onClick={onAll}>
          {t.allDates} <ChevronRight size={15} />
        </button>
      </div>
      {rows.length ? (
        <ul className="nv-rows">
          {rows.map((e) => {
            const Icon = e.positive ? ArrowDownLeft : e.amount ? ArrowUpRight : Lock;
            return (
              <li key={e.key} className="nv-next">
                <Icon size={18} aria-hidden="true" className={e.positive ? "in" : undefined} />
                <span>
                  {e.title}
                  <small>{formatDayShort(e.date)}</small>
                </span>
                <strong>{e.amount}</strong>
              </li>
            );
          })}
        </ul>
      ) : (
        <Missing action={t.add} onAction={onAdd}>
          {t.nothing}
        </Missing>
      )}
    </section>
  );
}
