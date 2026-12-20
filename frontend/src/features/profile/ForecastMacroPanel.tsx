import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { NumberRef } from "@/entities/explain/NumberRef";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms/forms";

const t = ru.forecastMacro;

/** Two switches of the profile: grow the plan's payments and incomes by official inflation in the forecast (off by default). */
export function ForecastMacroPanel() {
  const qc = useQueryClient();
  const me = useQuery(q.me);
  const forecast = useQuery({ ...q.balance(60), enabled: !!me.data });
  const save = useMutation({
    mutationFn: (patch: { indexPayments?: boolean; indexIncome?: boolean }) => api.updateMe(patch),
    onSuccess: async (u) => {
      qc.setQueryData(q.me.queryKey, u);
      await qc.invalidateQueries({ queryKey: ["balance"] });
    },
  });
  if (!me.data) return null;
  const on = !!me.data.indexPayments || !!me.data.indexIncome;
  const macro = forecast.data?.macro;
  return (
    <Panel anchor="forecast-macro" title={t.title}>
      <p className="nav-small">{t.intro}</p>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={!!me.data.indexPayments}
          disabled={save.isPending}
          onChange={(e) => save.mutate({ indexPayments: e.target.checked })}
        />{" "}
        {t.payments}
      </label>
      <p className="nav-small">{t.paymentsHint}</p>
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={!!me.data.indexIncome}
          disabled={save.isPending}
          onChange={(e) => save.mutate({ indexIncome: e.target.checked })}
        />{" "}
        {t.income}
      </label>
      <p className="nav-small">{t.incomeHint}</p>
      <p className="nav-small">
        <NumberRef id="forecast_macro">{t.inForecast}</NumberRef>
      </p>
      {on && macro && (
        <p className="nav-small">
          {macro.indexRate != null
            ? t.applied(
                String(macro.indexRate).replace(".", ","),
                macro.cpiMonth?.slice(0, 7) ?? "",
              )
            : t.notApplied}
        </p>
      )}
      <FormError error={save.error} />
    </Panel>
  );
}
