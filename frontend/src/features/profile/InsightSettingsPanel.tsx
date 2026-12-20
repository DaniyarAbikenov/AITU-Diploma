import { MoneyInput } from "@/shared/ui/money-input";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";
import { NumberInput } from "@/shared/ui/number-input";

const t = ru.insightSettings;
const fmt = (v: number, unit: string) =>
  unit === "share" ? `${Math.round(v * 100)} %` : String(v).replace(".", ",");

/** Thresholds of the smart insights (defaults marked) and opt-in of sensitive topics. */
export function InsightSettingsPanel({ notify }: { notify: (m: string) => void }) {
  const st = useQuery(q.insightSettings);
  const save = useWrite(api.updateInsightSettings, () => notify(ru.crud.saved));
  if (!st.data) return null;
  return (
    <Panel anchor="insight-settings" title={t.title}>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const thresholds: Record<string, number | null> = {};
          for (const x of st.data.thresholds) {
            const raw = String(f.get(x.key) ?? "")
              .trim()
              .replace(",", ".");
            const v = raw === "" ? null : Number(raw);
            const val = v != null && x.unit === "share" ? v / 100 : v;
            if (val === null ? !x.isDefault : val !== x.value) thresholds[x.key] = val;
          }
          const sensitive: Record<string, boolean> = {};
          for (const x of st.data.sensitive) sensitive[x.id] = f.get(`s_${x.id}`) === "on";
          const reminders: Record<string, boolean> = {};
          for (const x of st.data.reminders ?? []) reminders[x.id] = f.get(`r_${x.id}`) === "on";
          save.mutate({ thresholds, sensitive, reminders });
        }}
      >
        {st.data.thresholds.map((x) => (
          <label key={x.key} className="nav-field">
            {x.label} {x.unit === "share" ? "(%)" : ""}
            {x.unit === "money" ? (
              <MoneyInput
                name={x.key}
                min={0}
                defaultValue={x.isDefault ? "" : x.value}
                placeholder={t.default(fmt(x.default, x.unit))}
              />
            ) : (
              <NumberInput
                name={x.key}
                min={0}
                step={1}
                defaultValue={
                  x.isDefault ? "" : x.unit === "share" ? Math.round(x.value * 100) : x.value
                }
                placeholder={t.default(fmt(x.default, x.unit))}
              />
            )}
            {x.isDefault && <small className="nav-small">{t.byDefault}</small>}
          </label>
        ))}
        <h3>{t.sensitiveTitle}</h3>
        <p className="nav-small">{t.sensitiveText}</p>
        {st.data.sensitive.map((x) => (
          <label key={x.id} className="nav-checkbox">
            <input type="checkbox" name={`s_${x.id}`} defaultChecked={x.enabled} />
            {x.title}
          </label>
        ))}
        {!!st.data.reminders?.length && (
          <>
            <h3>{t.remindersTitle}</h3>
            <p className="nav-small">{t.remindersText}</p>
            {st.data.reminders.map((x) => (
              <label key={x.id} className="nav-checkbox">
                <input type="checkbox" name={`r_${x.id}`} defaultChecked={x.enabled} />
                {x.title}
              </label>
            ))}
          </>
        )}
        <button className="nav-primary" disabled={save.isPending}>
          {t.save}
        </button>
        <FormError error={save.error} />
      </form>
      <SavingsSwitch />
    </Panel>
  );
}

/** The person's own switch of the savings reminders and the payday plan. */
function SavingsSwitch() {
  const feed = useQuery(q.feed);
  const set = useWrite(api.setNudges, () => {});
  if (!feed.data) return null;
  return (
    <>
      <h3>{ru.nudges.enabledTitle}</h3>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={set.isPending ? set.variables : feed.data.enabled}
          disabled={set.isPending}
          onChange={(e) => set.mutate(e.target.checked)}
        />
        {ru.nudges.enabled}
      </label>
      <FormError error={set.error} />
    </>
  );
}
