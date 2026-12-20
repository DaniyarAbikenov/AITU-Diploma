import { useState } from "react";
import { api } from "@/shared/api/client";
import type { PlannedPayment } from "@/shared/api/types";
import { DateInput } from "@/shared/ui/date-input";
import { MoneyInput } from "@/shared/ui/money-input";
import { ru } from "@/shared/i18n/ru";
import {
  plannedFromPresets,
  presentPresets,
  YEARLY_PRESETS,
  type PresetValue,
} from "@/shared/lib/sinking-presets";
import { FormError } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.sinking;

/**
 * Common yearly payments with checkboxes: each checked one with an amount and a date becomes a yearly mandatory
 * expense, and the server opens a sinking fund («копилка») for it.
 */
export function YearlyPresets({
  planned,
  notify,
}: {
  planned: PlannedPayment[];
  notify: (m: string) => void;
}) {
  const have = presentPresets(planned);
  const [checked, setChecked] = useState<string[]>([]);
  const [missing, setMissing] = useState<string[]>([]);
  const add = useWrite(
    async (items: ReturnType<typeof plannedFromPresets>["items"]) => {
      for (const x of items) await api.addPlanned(x);
      return items.length;
    },
    (n) => {
      setChecked([]);
      notify(t.added(n));
    },
  );
  const toggle = (id: string, on: boolean) =>
    setChecked((xs) => (on ? [...xs, id] : xs.filter((x) => x !== id)));
  return (
    <details className="nav-presets">
      <summary>{t.presetsTitle}</summary>
      <p className="nav-small">{t.presetsHint}</p>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const values: Record<string, PresetValue> = {};
          for (const id of checked) {
            const a = f.get(`amount-${id}`);
            values[id] = {
              amount: a === null || a === "" ? null : Number(a),
              dueOn: (f.get(`due-${id}`) as string | null) || null,
            };
          }
          const r = plannedFromPresets(checked, values);
          setMissing(r.missing);
          if (r.missing.length === 0 && r.items.length) add.mutate(r.items);
        }}
      >
        {YEARLY_PRESETS.map((x) => {
          const on = checked.includes(x.id);
          return (
            <div key={x.id} className="nav-preset">
              <label className="nav-checkbox">
                <input
                  type="checkbox"
                  checked={on}
                  disabled={have.has(x.id)}
                  onChange={(e) => toggle(x.id, e.target.checked)}
                />
                {x.name}
                {have.has(x.id) && <span className="nav-small"> · {t.already}</span>}
              </label>
              {on && (
                <div className="nav-preset-fields">
                  <label className="nav-field">
                    {t.amount}
                    <MoneyInput
                      name={`amount-${x.id}`}
                      min={1}
                      step={1}
                      inputMode="numeric"
                      required
                    />
                  </label>
                  <label className="nav-field">
                    {t.due}
                    <DateInput name={`due-${x.id}`} required />
                  </label>
                </div>
              )}
            </div>
          );
        })}
        {missing.length > 0 && <p className="nav-small nav-danger">{t.fill(missing.join(", "))}</p>}
        <FormError error={add.error} />
        <button type="submit" className="nav-primary" disabled={!checked.length || add.isPending}>
          {t.addChecked}
        </button>
      </form>
    </details>
  );
}
