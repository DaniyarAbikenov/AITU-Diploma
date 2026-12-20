/** An income that ends or skips months, and a payment whose amount follows the season. */
import { MonthInput } from "@/shared/ui/date-input";
import { MoneyInput } from "@/shared/ui/money-input";
import { ru } from "@/shared/i18n/ru";
import { formatDate } from "@/shared/lib/format";
import { monthlyDate } from "@/shared/lib/safe-to-spend";
import { heating, MONTHS } from "@/shared/lib/season";

const t = ru.season;

/** «Доход не навсегда»: the month of the last payout; `value` is null while the income has no end. */
export function EndField({
  value,
  day,
  onChange,
}: {
  value: string | null;
  day: number;
  onChange: (v: string | null) => void;
}) {
  return (
    <>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={value !== null}
          onChange={(e) => onChange(e.target.checked ? "" : null)}
        />
        {t.ends}
      </label>
      {value !== null && (
        <label className="nav-field">
          {t.lastMonth}
          <MonthInput required value={value} onValueChange={onChange} />
          {value && day >= 1 && (
            <span className="nav-small">
              {t.lastPayout(
                formatDate(monthlyDate(+value.slice(0, 4), +value.slice(5, 7), day), true),
              )}
            </span>
          )}
        </label>
      )}
    </>
  );
}

/** «Есть месяцы без выплат»: `off` is the indexes of the months without money, null while there are none. */
export function OffMonthsField({
  off,
  onChange,
}: {
  off: number[] | null;
  onChange: (v: number[] | null) => void;
}) {
  return (
    <>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={off !== null}
          onChange={(e) => onChange(e.target.checked ? [] : null)}
        />
        {t.off}
      </label>
      {off !== null && (
        <fieldset className="nav-field">
          <legend>{t.offHint}</legend>
          <div className="nav-months">
            {MONTHS.map((name, i) => (
              <button
                type="button"
                key={name}
                aria-pressed={off.includes(i)}
                onClick={() => onChange(off.includes(i) ? off.filter((x) => x !== i) : [...off, i])}
              >
                {name}
              </button>
            ))}
          </div>
        </fieldset>
      )}
    </>
  );
}

/** «Сумма зависит от сезона»: 12 amounts; an empty one is the usual amount. */
export function SeasonAmounts({
  value,
  base,
  onChange,
}: {
  value: string[] | null;
  base: number;
  onChange: (v: string[] | null) => void;
}) {
  return (
    <>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={value !== null}
          onChange={(e) => onChange(e.target.checked ? Array(12).fill("") : null)}
        />
        {t.bySeason}
      </label>
      {value !== null && (
        <fieldset className="nav-field">
          <legend>{t.bySeasonHint}</legend>
          <button
            type="button"
            className="nav-secondary"
            disabled={!(base > 0)}
            onClick={() => onChange(heating(base))}
          >
            {t.heating}
          </button>
          {!(base > 0) && <span className="nav-small">{t.needBase}</span>}
          <div className="nav-month-amounts">
            {MONTHS.map((name, i) => (
              <label key={name}>
                {name}
                <MoneyInput
                  min={0}
                  placeholder={base > 0 ? String(base) : undefined}
                  value={value[i]}
                  onValueChange={(v) => onChange(value.map((x, j) => (j === i ? v : x)))}
                />
              </label>
            ))}
          </div>
        </fieldset>
      )}
    </>
  );
}
