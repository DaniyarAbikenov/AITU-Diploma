/** Two small cards of the overview: the week of everyday spending against the limit, and what comes next. */
import type { CSSProperties } from "react";
import { ArrowDownLeft, ArrowUpRight, ChevronRight, Lock } from "lucide-react";
import type { MoneyPlan } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDayShort, formatMoneyShort } from "@/shared/lib/format";
import { addDays } from "@/shared/lib/safe-to-spend";
import { money } from "@/shared/model/model";
import { useOpenDay } from "@/entities/day/day-context";
import { Missing } from "@/shared/ui/common";
import { monthEvents, type EventData } from "@/entities/plan/live-events";

const t = ru.live.home.glance;
const WEEKDAYS = ["вс", "пн", "вт", "ср", "чт", "пт", "сб"];
const weekday = (iso: string) => WEEKDAYS[new Date(iso + "T00:00:00").getDay()];

/** «12 тыс», «900»: the day's sum above its bar, the currency is in the heading. */
const short = (v: number) => formatMoneyShort(v).replace(" ₸", "");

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
  const openDay = useOpenDay();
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
      <div className="nv-bars">
        {week.map((d) => {
          const label = `${formatDayShort(d.date)}: ${money(d.amount)}`;
          const column = (
            <>
              <small>{short(d.amount)}</small>
              <span className="nv-bar">
                <i
                  className={limit && d.amount > limit ? "over" : undefined}
                  style={{ height: height(d.amount) }}
                />
              </span>
              <span>{weekday(d.date)}</span>
            </>
          );
          return openDay ? (
            <button
              key={d.date}
              type="button"
              aria-label={`${label}, операции за день`}
              aria-haspopup="dialog"
              title={label}
              onClick={() => openDay(d.date)}
            >
              {column}
            </button>
          ) : (
            <div key={d.date} title={label}>
              {column}
            </div>
          );
        })}
        {!!limit && <b style={{ "--level": Math.min(1, limit / top) } as CSSProperties} />}
      </div>
      {!!limit && (
        <p className="nav-small">
          {t.limit}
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
