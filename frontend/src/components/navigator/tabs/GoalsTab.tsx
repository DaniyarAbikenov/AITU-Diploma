import { Plus } from "lucide-react";
import { EstimateNote } from "@/components/kit";
import { DEMO_DATE, NAV_MODEL, goalMonths } from "@/lib/navigator";
import { GoalsScreen } from "../screens/GoalsScreen";
import { money, type DemoTabProps } from "../model";

export function GoalsTab({ s, open, animate }: DemoTabProps & { animate: boolean }) {
  const monthly = s.goals.reduce((a, g) => a + g.monthly, 0);
  return (
    <GoalsScreen
      animate={animate}
      summary={`Целей: ${s.goals.length} · накоплено ${money(s.goals.reduce((a, g) => a + g.saved, 0))}`}
      actions={
        <>
          <button className="nav-secondary" onClick={() => open({ type: "strategy" })}>
            Сравнить стратегии
          </button>
          <button className="nav-primary" onClick={() => open({ type: "goal" })}>
            <Plus size={17} /> Новая цель
          </button>
        </>
      }
      goals={s.goals.map((g) => {
        const reached = g.saved >= g.target,
          months = goalMonths(s, g);
        return {
          id: g.id,
          name: g.name,
          saved: g.saved,
          target: g.target,
          note: reached ? "Цель достигнута" : undefined,
          lines: [
            `${money(g.monthly)} / мес.`,
            ...(reached
              ? []
              : [
                  `При выбранном плане: ~${months} мес. Диапазон при взносах ±20%: ${Math.ceil(months / 1.2)}–${Math.ceil(months / 0.8)} мес.`,
                ]),
          ],
          actions: reached ? undefined : (
            <button className="nav-secondary" onClick={() => open({ type: "transfer", goal: g })}>
              Пополнить
            </button>
          ),
        };
      })}
      empty={<p>Целей пока нет.</p>}
      below={
        <section className="nv-block nv-below">
          <h2>Стратегия взносов</h2>
          <p>
            <strong>
              {s.strategy === "parallel" ? "Параллельные накопления" : "Сначала резерв"}
            </strong>
            . Суммарный план взносов — {money(monthly)} / мес.
          </p>
          {monthly > s.income - s.essential && (
            <p className="nav-warning">
              План взносов превышает остаток после обязательных расходов. Сроки условны: сократите
              взносы или пересмотрите доход.
            </p>
          )}
          <p className="nv-hint">
            Цели — части накопительного счёта. Пополнение перемещает деньги между счетами и не
            увеличивает общий капитал. Оценка сроков не учитывает инфляцию и доходность.
          </p>
          <EstimateNote asOf={DEMO_DATE} model={NAV_MODEL} />
        </section>
      }
    />
  );
}
