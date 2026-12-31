import { ChevronLeft, ChevronRight } from "lucide-react";
import { EventList, markNext, monthEvents } from "@/entities/plan";
import { useRowCancel } from "@/features/plan-edit";
import { formatMonth } from "@/shared/lib/navigator-live";
import { monthAt } from "@/shared/lib/plan-shares";
import { money } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import type { LiveProps } from "@/shared/model/types";
import { ru } from "@/shared/i18n/ru";

const t = ru.live.calendar;

/** Months ahead the picker reaches, counting the current one. */
const MONTHS = 12;

/** What comes in and goes out in a chosen month, from the payments and incomes below. */
export function MonthOutlook(
  props: LiveProps & { offset: number; setOffset: (n: number) => void },
) {
  const { today, notify, offset, setOffset } = props;
  const cancel = useRowCancel(notify);
  const month = monthAt(today, offset);
  const events = markNext(monthEvents(month, props), today);
  const sum = (sign: 1 | -1) =>
    events.reduce((a, e) => a + (e.kzt != null && Math.sign(e.kzt) === sign ? e.kzt : 0), 0);
  const income = sum(1),
    spend = -sum(-1);
  const unknown = events.filter((e) => e.kzt == null && e.amount === "—").length;
  const waiting = events.filter((e) => e.pending && e.kzt != null).length;
  const title = formatMonth(month);
  return (
    <Panel
      title={t.byMonth}
      action={
        <div className="nv-month-nav">
          <button
            aria-label={t.prevMonth}
            disabled={offset === 0}
            onClick={() => setOffset(offset - 1)}
          >
            <ChevronLeft size={20} />
          </button>
          <h3>{title.charAt(0).toUpperCase() + title.slice(1)}</h3>
          <button
            aria-label={t.nextMonth}
            disabled={offset >= MONTHS - 1}
            onClick={() => setOffset(offset + 1)}
          >
            <ChevronRight size={20} />
          </button>
        </div>
      }
    >
      <div className="nav-account">
        <span>{t.outIncome}</span>
        <strong className="nv-amount positive">{income ? `+${money(income)}` : "—"}</strong>
      </div>
      <div className="nav-account">
        <span>{t.outPayments}</span>
        <strong className="nv-amount">{spend ? money(-spend) : "—"}</strong>
      </div>
      <div className="nav-account">
        <span>{t.outLeft}</span>
        <strong className={`nv-amount ${income - spend >= 0 ? "positive" : ""}`}>
          {income || spend ? money(income - spend) : "—"}
        </strong>
      </div>
      <p className="nav-small">
        {t.outNoDaily}
        {waiting ? `. ${t.outWaiting(waiting)}` : ""}
        {unknown ? `. ${t.outUnknown(unknown)}` : ""}.
      </p>
      {events.length ? (
        <EventList events={events} onCancel={(e) => e.cancelId && cancel.planned(e.cancelId)} />
      ) : (
        <p>{t.outEmpty}</p>
      )}
    </Panel>
  );
}
