import { OperationsScreen } from "../screens/OperationsScreen";
import { Progress } from "../shared";
import { money, type DemoTabProps } from "../model";
import { demoOpRows } from "./demo-rows";

const BUDGETS = [
  ["Продукты", 80000],
  ["Кафе", 30000],
  ["Транспорт", 25000],
  ["Дом", 180000],
  ["Другое", 30000],
] as const;

export function TransactionsTab({
  s,
  m,
  open,
  search,
  setSearch,
  filter,
  setFilter,
}: DemoTabProps & {
  search: string;
  setSearch: (v: string) => void;
  filter: string;
  setFilter: (v: string) => void;
}) {
  const rows = s.transactions.filter(
    (t) =>
      (filter === "all" || t.kind === filter) &&
      `${t.name} ${t.category}`.toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <OperationsScreen
      figures={[
        { label: "Текущий счёт", value: money(m.checking) },
        { label: "Накопительный счёт", value: money(m.savings) },
        { label: "Расходы в демо-периоде", value: money(m.expenses) },
      ]}
      listTitle="История операций"
      search={{ label: "Найти операцию", value: search, onChange: setSearch }}
      filters={
        <select
          aria-label="Тип операции"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="all">Все операции</option>
          <option value="expense">Расходы</option>
          <option value="income">Доходы</option>
          <option value="transfer">Переводы в цели</option>
        </select>
      }
      rows={demoOpRows(rows, open)}
      empty={{ title: "Пока нет операций", text: "Измените фильтр или добавьте первую операцию." }}
      aside={{
        title: "Расходы по категориям",
        content: (
          <section className="nv-block">
            <div className="nv-block-head">
              <h2>Расходы по категориям</h2>
            </div>
            {BUDGETS.map(([name, budget]) => {
              const spent = s.transactions
                .filter((t) => t.kind === "expense" && t.category === name)
                .reduce((a, t) => a + t.amount, 0);
              return (
                <div key={name} className="nv-category">
                  <div>
                    <strong>{name}</strong>
                    <span className={spent > budget ? "nav-danger" : ""}>
                      {money(spent)} из {money(budget)}
                    </span>
                  </div>
                  <Progress value={(spent / budget) * 100} label={`Бюджет ${name}`} />
                  {spent > budget && (
                    <p className="nav-small nav-danger">
                      Выше демонстрационного лимита на {money(spent - budget)}
                    </p>
                  )}
                </div>
              );
            })}
            <p className="nv-hint">
              Демонстрационные месячные лимиты. История содержит операции за 24–27 ноября.
            </p>
          </section>
        ),
      }}
    />
  );
}
