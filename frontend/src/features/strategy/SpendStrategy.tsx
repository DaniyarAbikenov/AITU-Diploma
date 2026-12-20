import type { MoneyPlan, SpendStrategyId } from "@/shared/api/types";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { goalLine, shownStrategy } from "@/shared/lib/spend-strategy";
import { dayCount, money } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { useWrite } from "@/shared/ui/hooks";
import type { LiveProps } from "@/shared/model/types";

const t = ru.strategy;
const ORDER: SpendStrategyId[] = ["save", "normal", "max"];

/** The three spending paces on top of the limit (SoT-015). Every figure is the server's: the screen only shows it. */
export function SpendStrategy({
  data,
  go,
  notify,
}: { data: MoneyPlan } & Pick<LiveProps, "go" | "notify">) {
  const s = data.strategies;
  const pick = useWrite(
    (id: SpendStrategyId) => api.setSpendStrategy(id),
    () => notify(t.saved),
  );
  if (!s) return null;
  const shown = pick.isPending && pick.variables ? pick.variables : shownStrategy(s);
  const p = s.items.find((x) => x.id === shown)!;
  const max = s.items.find((x) => x.id === "max")!;
  const goal = goalLine(p);
  return (
    <Panel
      title={t.title}
      anchor="strategy"
      action={
        <div className="nav-mode-switch" role="group" aria-label={t.switch}>
          {ORDER.map((id) => (
            <button
              key={id}
              type="button"
              className={shown === id ? "active" : ""}
              aria-pressed={shown === id}
              disabled={pick.isPending}
              onClick={() => id !== shown && pick.mutate(id)}
            >
              {t.names[id]}
            </button>
          ))}
        </div>
      }
    >
      {p.daily === null ? (
        <Missing action={t.addNeeds} onAction={() => go("payments", { focus: "needs" })}>
          {t.none}
        </Missing>
      ) : (
        <>
          <p>
            <strong>{money(p.daily)}</strong> {t.perDay}
            {s.lowData && p.source !== "limit" && (
              <>
                {" "}
                <span className="nav-pill warn">
                  {t.lowData}: {t.lowDataDays(s.historyDays, s.enoughDays)}
                </span>
              </>
            )}
          </p>
          {p.source === "history" && (
            <p className="nav-small">{t.window(dayCount(s.windowDays))}</p>
          )}
          <p className="nav-small">
            {t.until(dayCount(s.days))}
            {s.needsPerDay ? <> {t.withNeeds(money(s.needsPerDay))}</> : null}
          </p>
          <p>{t.about[p.id]}</p>
          {p.capped && <p className="nav-small">{t.capped(money(max.daily ?? 0))}</p>}
          {p.source === "stated" && <p className="nav-small">{t.stated}</p>}
          {s.lowData && p.source === "history" && (
            <p className="nav-small">{t.lowDataText(s.historyDays, s.windowDays)}</p>
          )}
          {p.id === "max" && s.goalReserve > 0 && (
            <p className="nav-small">{t.goalReserve(money(s.goalReserve))}</p>
          )}
          {goal && <p>{goal}</p>}
        </>
      )}
      {pick.isError && (
        <p className="nav-error" role="alert">
          {pick.error.message}
        </p>
      )}
      <p className="nav-small">{t.limitNote}</p>
    </Panel>
  );
}
