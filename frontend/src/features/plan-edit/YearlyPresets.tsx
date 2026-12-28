import { useState } from "react";
import { api } from "@/shared/api/client";
import type { PlannedPayment } from "@/shared/api/types";
import { DateInput } from "@/shared/ui/date-input";
import { MoneyInput } from "@/shared/ui/money-input";
import { ru } from "@/shared/i18n/ru";
import { presentPresets, YEARLY_PRESETS } from "@/shared/lib/sinking-presets";
import { FormError } from "@/features/forms";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.sinking;

/**
 * A yearly payment: the name is free text, the usual ones are only suggestions (chips). Each one becomes a yearly
 * mandatory expense, and the server opens a sinking fund («копилка») for it. Several can be added in a row.
 */
export function YearlyPresets({
  planned,
  notify,
}: {
  planned: PlannedPayment[];
  notify: (m: string) => void;
}) {
  const have = presentPresets(planned);
  const [name, setName] = useState("");
  const [round, setRound] = useState(0); // a new key empties the amount and the date after an add
  const [missing, setMissing] = useState(false);
  const add = useWrite(
    (x: Parameters<typeof api.addPlanned>[0]) => api.addPlanned(x),
    () => {
      setName("");
      setRound((n) => n + 1);
      notify(t.added(1));
    },
  );
  return (
    <details className="nav-presets">
      <summary>{t.presetsTitle}</summary>
      <p className="nav-small">{t.presetsHint}</p>
      <form
        className="nav-form"
        key={round}
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const amount = Number(f.get("amount"));
          const dueOn = (f.get("due") as string | null) || null;
          const label = name.trim();
          if (!label || !(amount > 0) || !dueOn) {
            setMissing(true);
            return;
          }
          setMissing(false);
          const preset = YEARLY_PRESETS.find(
            (x) => x.name.toLocaleLowerCase("ru") === label.toLocaleLowerCase("ru"),
          );
          add.mutate({
            name: label,
            direction: "expense",
            amount,
            dueOn,
            repeat: "yearly",
            mandatory: true,
            movable: false,
            category: preset?.category ?? null,
          });
        }}
      >
        <label className="nav-field">
          {t.name}
          <input
            value={name}
            maxLength={100}
            placeholder={t.namePlaceholder}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <div className="nav-chips" role="group" aria-label={t.suggestions}>
          {YEARLY_PRESETS.filter((x) => !have.has(x.id)).map((x) => (
            <button
              key={x.id}
              type="button"
              className="nav-chip"
              aria-pressed={name.trim().toLocaleLowerCase("ru") === x.name.toLocaleLowerCase("ru")}
              onClick={() => setName(x.name)}
            >
              {x.name}
            </button>
          ))}
        </div>
        <div className="nav-preset-fields">
          <label className="nav-field">
            {t.amount}
            <MoneyInput name="amount" min={1} step={1} inputMode="numeric" />
          </label>
          <label className="nav-field">
            {t.due}
            <DateInput name="due" />
          </label>
        </div>
        {missing && <p className="nav-small nav-danger">{t.fillOne}</p>}
        <FormError error={add.error} />
        <button type="submit" className="nav-primary" disabled={add.isPending}>
          {t.addOne}
        </button>
      </form>
    </details>
  );
}
