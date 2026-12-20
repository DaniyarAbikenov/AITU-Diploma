import type { ReactNode } from "react";
import type { Reserve } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { money } from "@/shared/model/model";
import { reserveStep } from "@/shared/lib/reserve-step";
import { FactChip, FactRows } from "@/shared/ui/FactChip";

const t = ru.reserveCard;
/** The ruler ends at half a year: more than that reads the same. */
const SCALE_DAYS = 180;
const MONTH = 30;

const at = (days: number) => `${(Math.min(Math.max(days, 0), SCALE_DAYS) / SCALE_DAYS) * 100}%`;

/** «Запас спокойствия»: how long the savings alone cover the essential expenses with no income. The figures are the
 * server's (`accounts.reserve` of GET /money-plan); nothing is counted here. */
export function ReserveCard({
  reserve,
  days,
  missing,
  note,
}: {
  reserve: Reserve;
  /** The figure as a node that explains itself. */
  days: ReactNode;
  /** Shown instead of the number when it cannot be counted. */
  missing?: ReactNode;
  note?: ReactNode;
}) {
  const d = reserve.days;
  const months = d === null ? 0 : Math.round(d / MONTH);
  return (
    <div className="nv-reserve">
      <h3>{ru.live.home.reserveTitle}</h3>
      {d === null ? (
        <p className="nv-hint">{missing}</p>
      ) : (
        <>
          <p className="nv-reserve-value">
            <strong>{days}</strong> <span>{months < 1 ? t.underMonth : t.months(months)}</span>
          </p>
          <div
            className="nv-ruler"
            role="img"
            aria-label={t.scale(ru.live.home.reserveDays(d), SCALE_DAYS)}
          >
            <span className="nv-ruler-bar" aria-hidden="true">
              <i />
              <i />
              <i />
              <b style={{ left: at(d) }} />
            </span>
            <span className="nv-ruler-marks" aria-hidden="true">
              <span style={{ left: at(MONTH) }}>{t.monthMark}</span>
              <span style={{ left: at(reserve.targetDays) }}>{t.targetMark}</span>
            </span>
          </div>
        </>
      )}
      {note && <p className="nav-small">{note}</p>}
      <dl className="nv-reserve-tiles">
        <div>
          <dt>{t.savings}</dt>
          <dd>{reserve.savings === null ? ru.common.unknown : money(reserve.savings)}</dd>
        </div>
        {!!reserve.onGoals && (
          <div>
            <dt>{t.onGoals}</dt>
            <dd>{money(reserve.onGoals)}</dd>
          </div>
        )}
        {!!reserve.earmarked && (
          <div>
            <dt>{t.earmarked}</dt>
            <dd>{money(reserve.earmarked)}</dd>
          </div>
        )}
      </dl>
      {d !== null && reserveStep(reserve.essentialMonth) !== null && (
        <p className="nv-reserve-step">{t.step(money(reserveStep(reserve.essentialMonth)!))}</p>
      )}
      <FactChip
        className="nv-link"
        title={t.how}
        sheet={() => (
          <>
            <p>{t.lead}</p>
            <p>
              <strong>{t.notRunOut}</strong>
            </p>
            {d !== null && reserve.savings !== null && reserve.essentialMonth !== null && (
              <>
                <FactRows
                  rows={[
                    [t.savings, money(reserve.savings)],
                    ...(reserve.earmarked
                      ? [[t.earmarked, money(reserve.earmarked)] as [string, string]]
                      : []),
                    [t.essential, money(reserve.essentialMonth)],
                  ]}
                />
                <p>
                  {t.formula(
                    money((reserve.savings ?? 0) - (reserve.earmarked ?? 0)),
                    money(reserve.essentialMonth),
                    String(d),
                  )}
                </p>
              </>
            )}
            <p className="nav-small">{t.notIncluded}</p>
          </>
        )}
      >
        {t.how}
      </FactChip>
    </div>
  );
}
