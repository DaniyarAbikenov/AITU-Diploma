import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { PriceRow } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { getSession } from "@/shared/lib/auth";
import { formatDate } from "@/shared/lib/format";
import { money } from "@/shared/model/model";
import { MoneyInput } from "@/shared/ui/money-input";
import { Select } from "@/shared/ui/select";
import { Panel } from "@/shared/ui/shared";
import { FormError } from "@/features/forms";
import { CityPicker } from "@/features/city";

const t = ru.prices;

/** Prices of the city: the official figure (stat.gov.kz), the median of several people, and the person's own price.
 * Nobody is asked for a store; the shared figure appears only when enough different people gave a price. */
export function PricesPanel() {
  const qc = useQueryClient();
  const [city, setCity] = useState(getSession()?.user.city || "Алматы");
  const [item, setItem] = useState("");
  const [price, setPrice] = useState("");
  const table = useQuery({ queryKey: ["prices", city], queryFn: () => api.prices(city) });
  const rows = table.data?.rows ?? [];
  const refresh = () => qc.invalidateQueries({ queryKey: ["prices"] });
  const save = useMutation({
    mutationFn: () => api.putPrice({ city, item, price: Number(price) }),
    onSuccess: () => {
      setItem("");
      setPrice("");
      refresh();
    },
  });
  const drop = useMutation({
    mutationFn: (i: string) => api.deletePrice(city, i),
    onSuccess: refresh,
  });
  const chosen = rows.find((r) => r.item === item);
  return (
    <Panel title={t.title} anchor="prices">
      <p className="nav-small">{t.intro}</p>
      <CityPicker value={city} onChange={setCity} />
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (item && Number(price) > 0) save.mutate();
        }}
      >
        <label className="nav-field">
          {t.item}
          <Select value={item} onChange={(e) => setItem(e.target.value)} aria-label={t.item}>
            <option value="" disabled>
              {t.pick}
            </option>
            {rows.map((r) => (
              <option key={r.item} value={r.item}>
                <span className="nav-opt">
                  <strong>{r.item}</strong>
                  <small>{hint(r)}</small>
                </span>
              </option>
            ))}
          </Select>
        </label>
        <label className="nav-field">
          {chosen ? t.priceFor(chosen.unit) : t.price}
          <MoneyInput value={price} onValueChange={setPrice} step="any" aria-label={t.price} />
        </label>
        <p className="nav-small">{t.noStore}</p>
        <div className="nav-actions">
          <button
            className="nav-primary"
            disabled={!item || !(Number(price) > 0) || save.isPending}
          >
            {t.save}
          </button>
        </div>
        <FormError error={save.error ?? drop.error} />
      </form>
      {table.isPending ? null : (
        <table className="nav-prices">
          <thead>
            <tr>
              <th>{t.item}</th>
              <th>{t.official}</th>
              <th>{t.people}</th>
              <th>{t.mine}</th>
            </tr>
          </thead>
          <tbody>
            {rows
              .filter((r) => r.official != null || r.peopleCount > 0 || r.mine != null)
              .map((r) => (
                <tr key={r.item}>
                  <td>
                    {r.item}
                    <small className="nav-small"> · {r.unit}</small>
                  </td>
                  <td>
                    {r.official != null ? money(r.official) : "—"}
                    {r.officialAsOf && (
                      <small className="nav-small"> {formatDate(r.officialAsOf, true)}</small>
                    )}
                  </td>
                  <td>
                    {r.people != null ? (
                      <>
                        {money(r.people)}
                        <small className="nav-small"> {t.count(r.peopleCount)}</small>
                      </>
                    ) : r.peopleCount > 0 ? (
                      <small className="nav-small">
                        {t.few(r.peopleCount, table.data!.minPeople)}
                      </small>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td>
                    {r.mine != null ? (
                      <>
                        {money(r.mine)}{" "}
                        <button className="nav-text-button" onClick={() => drop.mutate(r.item)}>
                          {t.remove}
                        </button>
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      )}
      {table.data && !rows.some((r) => r.official != null) && (
        <p className="nav-small">{t.noOfficial(city)}</p>
      )}
    </Panel>
  );
}

const hint = (r: PriceRow) =>
  r.official != null ? `${r.unit} · ${t.byStat(money(r.official))}` : r.unit;
