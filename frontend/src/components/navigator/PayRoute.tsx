import { Plus } from "lucide-react";
import { DEMO_DATE, type NavScheduled } from "@/lib/navigator";
import { formatDate } from "@/lib/format";
import { dayCount, money, type DemoTabProps } from "./model";

/** Payment days drawn as separate stops; later ones are folded into one. */
const SHOWN_DAYS = 3;

function byDate(payments: NavScheduled[]) {
  const days: { date: string; items: NavScheduled[] }[] = [];
  for (const p of payments) {
    if (days.at(-1)?.date === p.date) days.at(-1)!.items.push(p);
    else days.push({ date: p.date, items: [p] });
  }
  return days;
}
const total = (items: NavScheduled[]) => items.reduce((a, p) => a + p.amount, 0);

/**
 * The demo overview's answer: the daily limit, the dated way from today to the salary and the
 * arithmetic behind the limit. Stops are spaced evenly, so the line shows order, not duration.
 */
export function PayRoute({ s, m, open }: Pick<DemoTabProps, "s" | "m" | "open">) {
  const days = byDate(m.payments),
    shown = days.slice(0, SHOWN_DAYS),
    later = days.slice(SHOWN_DAYS).flatMap((d) => d.items);
  return (
    <section className="nav-route" aria-labelledby="nav-route-title">
      <h1 id="nav-route-title">Можно тратить</h1>
      <p className="nav-route-amount">
        <strong>{money(m.daily)}</strong> <span>в день</span>
      </p>
      <p className="nav-route-period">
        <span>до {formatDate(m.until)} включительно</span> <span>· {dayCount(m.days)}</span>
      </p>
      <p className="nav-route-note">
        {m.deficit > 0
          ? `Не хватает ${money(m.deficit)} на платежи за этот срок. На повседневные траты по расчёту ничего не остаётся.`
          : "Продукты и другие повседневные траты — из этой суммы. Взносы на цели не вычтены."}
      </p>
      <ol className="nav-route-stops" aria-label="Что впереди до зарплаты">
        <li className="today">
          <span className="when">Сегодня, {formatDate(DEMO_DATE)}</span>
          <span className="what">На счёте</span>
          <strong>{money(m.checking)}</strong>
        </li>
        {shown.map(({ date, items }, i) => (
          <li key={date} className={i === 0 ? "next" : undefined}>
            <span className="when">
              {date === DEMO_DATE ? "Сегодня, " : ""}
              {formatDate(date)}
              {i === 0 && (
                <b>{items.length > 1 ? " · ближайшие платежи" : " · ближайший платёж"}</b>
              )}
            </span>
            <span className="what">
              {items[0].name}
              {items.length > 1 ? ` и ещё ${items.length - 1}` : ""}
            </span>
            <strong>{money(-total(items))}</strong>
          </li>
        ))}
        {later.length > 0 && (
          <li>
            <span className="when">
              {formatDate(later[0].date)}
              {later.at(-1)!.date !== later[0].date && ` – ${formatDate(later.at(-1)!.date)}`}
            </span>
            <button className="what" onClick={() => open({ type: "safe" })}>
              Ещё платежи: {later.length}
            </button>
            <strong>{money(-total(later))}</strong>
          </li>
        )}
        {days.length === 0 && (
          <li>
            <span className="when">По {formatDate(m.until)}</span>
            <span className="what">В расписании нет платежей за этот срок.</span>
          </li>
        )}
        <li className="salary">
          <span className="when">{formatDate(s.nextSalaryDate)} · не входит в расчёт</span>
          <span className="what">Зарплата</span>
          <strong>+{money(s.income)}</strong>
        </li>
      </ol>
      <div className="nav-route-foot">
        <div>
          <p>
            {money(m.checking)} на счёте − {money(m.committed)} платежей
            {m.deficit > 0 ? (
              <>
                : <strong>не хватает {money(m.deficit)}</strong>
              </>
            ) : (
              <>
                {" "}
                = <strong>{money(m.free)}</strong> на {dayCount(m.days)}
              </>
            )}
          </p>
          <button className="nav-route-link" onClick={() => open({ type: "safe" })}>
            Как мы это посчитали?
          </button>
        </div>
        <button className="nav-primary" onClick={() => open({ type: "transaction" })}>
          <Plus size={18} /> Добавить операцию
        </button>
      </div>
    </section>
  );
}
