import { DEMO_DATE, NAV_QUESTS } from "@/shared/lib/navigator";
import { formatDate } from "@/shared/lib/format";
import { Companion } from "@/entities/path/Companion";
import { readAnimations } from "@/shared/lib/navigator-effects";
import { OverviewScreen } from "@/widgets/overview/OverviewScreen";
import { PayHero, type Stop } from "@/entities/plan/PayHero";
import { paymentStops } from "@/entities/plan/stops";
import { dayCount, money, type DemoTabProps } from "@/shared/model/model";
import { demoOpRows } from "./demo-rows";

function demoStops({ s, m }: Pick<DemoTabProps, "s" | "m">): Stop[] {
  const payments = paymentStops(m.payments, DEMO_DATE);
  return [
    {
      key: "today",
      kind: "today",
      date: DEMO_DATE,
      when: `Сегодня, ${formatDate(DEMO_DATE)}`,
      what: "На счёте",
      amount: money(m.checking),
    },
    ...(payments.length
      ? payments
      : [
          {
            key: "none",
            kind: "info",
            when: `По ${formatDate(m.until)}`,
            what: "В расписании нет платежей за этот срок.",
          } satisfies Stop,
        ]),
    {
      key: "salary",
      kind: "salary",
      date: s.nextSalaryDate,
      when: `${formatDate(s.nextSalaryDate)} · в лимит не входит`,
      what: "Зарплата",
      amount: `+${money(s.income)}`,
    },
  ];
}

export function HomeTab({ s, m, open, go }: DemoTabProps) {
  const quest = NAV_QUESTS.find((q) => !s.completed.includes(q.id));
  const short = m.deficit > 0;
  return (
    <OverviewScreen
      hero={
        <PayHero
          title="Можно тратить"
          amount={money(m.daily)}
          period={
            <>
              <span>до {formatDate(m.until)} включительно</span> <span>· {dayCount(m.days)}</span>
            </>
          }
          alert={
            short
              ? `Не хватает ${money(m.deficit)} на платежи за этот срок. На повседневные траты по расчёту ничего не остаётся.`
              : undefined
          }
          note={
            short
              ? undefined
              : "Продукты и другие повседневные траты — из этой суммы. Взносы на цели не вычтены."
          }
          stops={demoStops({ s, m })}
          summary={
            <>
              {money(m.checking)} на счёте − {money(m.committed)} платежей
              {short ? (
                <>
                  : <strong>не хватает {money(m.deficit)}</strong>
                </>
              ) : (
                <>
                  {" "}
                  = <strong>{money(m.free)}</strong> на {dayCount(m.days)}
                </>
              )}
            </>
          }
          calculation={{
            title: "Как посчитана сумма на день",
            description: `Демоданные на ${formatDate(DEMO_DATE, true)}`,
            rows: [
              ["На текущем счёте", money(m.checking)],
              ...m.payments.map((p): [string, string] => [
                `${formatDate(p.date)} · ${p.name}`,
                money(-p.amount),
              ]),
              [
                `Платежи по ${formatDate(m.until)}`,
                m.payments.length ? money(-m.committed) : "нет в расписании",
              ],
              [
                short ? "Не хватает на платежи" : "Остаток после платежей",
                money(short ? m.deficit : m.free),
              ],
              [`Дней по ${formatDate(m.until)} включительно`, dayCount(m.days)],
              ["Можно тратить в день", money(m.daily)],
            ],
            notes: [
              "Остаток после платежей делим на дни, считая сегодняшний, и округляем вниз до целых тенге. Если на платежи не хватает денег, получается 0 ₸. После новой траты остаток снова делится на все дни срока, поэтому это не отдельный остаток на сегодня.",
              `Продукты, транспорт и другие повседневные траты — из этой суммы. Взносы на цели не вычтены: по плану это ${money(s.goals.reduce((a, g) => a + g.monthly, 0))} в месяц. Уже накопленное на цели и резерв лежит на отдельном накопительном счёте и в расчёт не входит. Зарплата ${formatDate(s.nextSalaryDate)} тоже не входит.`,
              "Расписание и дата зарплаты зафиксированы для демо. Аренда и коммунальные услуги, списанные 25 ноября, относятся к прошлому периоду. Если добавить такой платёж вручную, он останется в расписании и будет учтён дважды.",
            ],
          }}
        />
      }
      goals={{
        rows: s.goals.slice(0, 3),
        empty: <p className="nav-small">Целей пока нет.</p>,
        onAll: () => go("goals"),
      }}
      step={
        <section className="nv-block nv-step">
          <Companion size={64} mood={short ? "support" : "neutral"} animated={readAnimations()} />
          <div>
            <h2>{quest ? "Следующий шаг" : "Все задания выполнены"}</h2>
            <p>{quest ? `${quest.title} · +${quest.xp} XP` : "Уровень и XP — в «Моём пути»."}</p>
          </div>
          <button className="nav-secondary" onClick={() => go("quests")}>
            Открыть мой путь
          </button>
        </section>
      }
      indicators={[
        {
          key: "score",
          label: "Финансовая устойчивость",
          value: `${m.score} / 100`,
          action: { label: "Из чего складывается", onClick: () => open({ type: "score" }) },
        },
        {
          key: "reserve",
          label: "Запас спокойствия",
          value: dayCount(m.runway),
          hint: "Резерв на обязательные расходы",
        },
        {
          key: "capital",
          label: "Чистый капитал",
          value: money(m.capital),
          hint: "Счета и накопления · долгов в демо нет",
        },
      ]}
      recent={{
        rows: demoOpRows(s.transactions, open).slice(0, 4),
        empty: <p className="nav-small">Пока нет операций.</p>,
        onAll: () => go("transactions"),
      }}
    />
  );
}
