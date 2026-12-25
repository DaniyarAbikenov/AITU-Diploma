import { useState } from "react";
import { ru } from "@/shared/i18n/ru";
import { DateInput } from "@/shared/ui/date-input";
import {
  periodProblem,
  presetPeriod,
  samePeriod,
  type Period,
  type PeriodPreset,
} from "@/shared/lib/period";
import { within } from "@/shared/lib/date-input";
import { todayIn } from "@/shared/lib/safe-to-spend";
import "./period-input.css";

const t = ru.period;
const AHEAD: PeriodPreset[] = ["thisMonth", "nextMonth", "days30", "days90"];
const BEHIND: PeriodPreset[] = ["thisMonth", "prevMonth", "last30", "last90"];

type Props = {
  value: Period;
  /** Gets a whole valid period only: nothing is sent while a field is empty or the dates are the wrong way round. */
  onChange: (p: Period) => void;
  /** ISO bounds for both fields */
  min?: string;
  max?: string;
  /** The start is not a choice (a balance forecast starts today): the first field is shown but locked. */
  fixedFrom?: boolean;
  /** Longest period in days */
  maxDays?: number;
  /** A history, not a forecast: the quick buttons look back from today. */
  past?: boolean;
  presets?: PeriodPreset[];
  today?: string;
  label?: string;
};

/**
 * Two date fields, «с» and «по», plus quick buttons that only fill them in. The period can be any two days;
 * the fields keep what is typed until it is a valid pair, then `onChange` gets it.
 */
export function PeriodInput({
  value,
  onChange,
  min,
  max,
  fixedFrom,
  maxDays,
  past,
  presets = past ? BEHIND : AHEAD,
  today = todayIn(),
  label,
}: Props) {
  const [draft, setDraft] = useState(value);
  const [seen, setSeen] = useState(value);
  if (!samePeriod(value, seen)) {
    setSeen(value);
    setDraft(value);
  }
  const problem = periodProblem(draft, maxDays);
  const edit = (next: Period) => {
    setDraft(next);
    if (
      !periodProblem(next, maxDays) &&
      (fixedFrom || within(next.from, min, max)) &&
      within(next.to, min, max)
    )
      onChange(next);
  };
  const quick = presets
    .map((k) => ({
      k,
      p: fixedFrom ? { ...presetPeriod(k, today, past), from: value.from } : presetPeriod(k, today),
    }))
    .filter(
      ({ p }) =>
        within(p.to, min, max) &&
        (fixedFrom || within(p.from, min, max)) &&
        !periodProblem(p, maxDays),
    );
  return (
    <div className="period-input" role="group" aria-label={label ?? t.label}>
      <div className="period-fields">
        <label>
          <span className="nav-small">{t.from}</span>
          <DateInput
            value={draft.from}
            min={fixedFrom ? undefined : min}
            max={fixedFrom ? undefined : max}
            disabled={fixedFrom}
            presets="none"
            aria-label={t.from}
            onValueChange={(from) => edit({ ...draft, from })}
          />
        </label>
        <label>
          <span className="nav-small">{t.to}</span>
          <DateInput
            value={draft.to}
            min={min}
            max={max}
            presets="none"
            aria-label={t.to}
            onValueChange={(to) => edit({ ...draft, to })}
          />
        </label>
      </div>
      {problem && problem !== "empty" && (
        <p className="nav-error" role="alert">
          {problem === "order" ? t.order : t.long(maxDays ?? 0)}
        </p>
      )}
      <div className="nav-mode-switch" role="group" aria-label={t.quick}>
        {quick.map(({ k, p }) => (
          <button
            key={k}
            type="button"
            className={samePeriod(p, value) ? "active" : ""}
            aria-pressed={samePeriod(p, value)}
            onClick={() => edit(p)}
          >
            {t[k]}
          </button>
        ))}
      </div>
    </div>
  );
}
