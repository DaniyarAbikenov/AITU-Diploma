import { anchorId, objectAnchor } from "@/shared/lib/nav-target";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { Asset, AssetIn, AssetKind } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { formatDay } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { MoneyInput } from "@/shared/ui/money-input";
import { DateInput } from "@/shared/ui/date-input";
import { Select } from "@/shared/ui/select";

const t = ru.assets;
const KINDS = Object.keys(t.kind) as AssetKind[];
const opt = (v: FormDataEntryValue | null) =>
  v === null || String(v).trim() === "" ? null : Number(v);

/** One asset form for the profile and the onboarding: value in tenge, date, rent and lien are the user's words. */
export function AssetForm({
  asset,
  today,
  onSaved,
  onCancel,
  notify,
}: {
  asset?: Asset | null;
  today: string;
  onSaved: () => void;
  onCancel?: () => void;
  notify: (m: string) => void;
}) {
  const [income, setIncome] = useState(asset?.producesIncome ?? false),
    [lien, setLien] = useState(asset?.encumbered ?? false);
  const save = useWrite(
    (v: AssetIn) => (asset ? api.updateAsset(asset.id, v) : api.addAsset(v)),
    () => {
      notify(ru.crud.saved);
      onSaved();
    },
  );
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        save.mutate({
          kind: String(f.get("kind")) as AssetKind,
          name: String(f.get("name")).trim(),
          value: Number(f.get("value")),
          valuedOn: String(f.get("valuedOn") || today),
          producesIncome: income,
          monthlyIncome: income ? opt(f.get("monthlyIncome")) : null,
          encumbered: lien,
          debt: lien ? opt(f.get("debt")) : null,
        });
      }}
    >
      <label className="nav-field">
        {t.name}
        <input
          name="name"
          required
          maxLength={200}
          placeholder={t.namePlaceholder}
          defaultValue={asset?.name}
        />
      </label>
      <label className="nav-field">
        {t.kindLabel}
        <Select name="kind" defaultValue={asset?.kind ?? "property"}>
          {KINDS.map((k) => (
            <option key={k} value={k}>
              {t.kind[k]}
            </option>
          ))}
        </Select>
      </label>
      <label className="nav-field">
        {t.value}
        <MoneyInput name="value" min={1} step={1} required defaultValue={asset?.value} />
      </label>
      <label className="nav-field">
        {t.valuedOn}
        <DateInput name="valuedOn" max={today} defaultValue={asset?.valuedOn ?? today} required />
      </label>
      <label className="nav-checkbox">
        <input type="checkbox" checked={income} onChange={(e) => setIncome(e.target.checked)} />
        {t.producesIncome}
      </label>
      {income && (
        <label className="nav-field">
          {t.monthlyIncome}
          <MoneyInput
            name="monthlyIncome"

            min={1}
            step={1}
            defaultValue={asset?.monthlyIncome ?? ""}
          />
        </label>
      )}
      <label className="nav-checkbox">
        <input type="checkbox" checked={lien} onChange={(e) => setLien(e.target.checked)} />
        {t.encumbered}
      </label>
      {lien && (
        <label className="nav-field">
          {t.debt}
          <MoneyInput name="debt" min={0} step={1} defaultValue={asset?.debt ?? ""} />
        </label>
      )}
      <div className="nav-actions">
        <button className="nav-primary" disabled={save.isPending}>
          {ru.common.save}
        </button>
        {onCancel && (
          <button type="button" className="nav-secondary" onClick={onCancel}>
            {ru.common.cancel}
          </button>
        )}
      </div>
      <FormError error={save.error} />
    </form>
  );
}

export function AssetRows({
  assets,
  today,
  notify,
}: {
  assets: Asset[];
  today: string;
  notify: (m: string) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const remove = useWrite(
    (id: string) => api.deleteAsset(id),
    () => notify(ru.crud.deleted),
  );
  return (
    <div className="nav-live-list">
      {assets.map((a) =>
        editing === a.id ? (
          <AssetForm
            key={a.id}
            asset={a}
            today={today}
            notify={notify}
            onSaved={() => setEditing(null)}
            onCancel={() => setEditing(null)}
          />
        ) : (
          <div className="nav-live-row" key={a.id} id={anchorId(objectAnchor("asset", a.id))}>
            <div>
              <strong>{a.name}</strong> <span className="nav-pill">{t.kind[a.kind]}</span>
              <p className="nav-small">
                {t.valuedAt(formatDay(a.valuedOn))}
                {a.producesIncome && a.monthlyIncome ? ` · ${t.rent(money(a.monthlyIncome))}` : ""}
                {a.encumbered && a.debt ? ` · ${t.lien(money(a.debt))}` : ""}
                {a.encumbered && a.debt ? ` · ${t.equity(money(a.equity))}` : ""}
              </p>
            </div>
            <strong>{money(a.value)}</strong>
            <div className="nav-actions">
              <button className="nav-text-button" onClick={() => setEditing(a.id)}>
                {t.change}
              </button>
              <button
                className="nav-text-button"
                disabled={remove.isPending}
                onClick={async () =>
                  (await confirmed(t.deleteConfirm(a.name))) && remove.mutate(a.id)
                }
              >
                {ru.common.delete}
              </button>
            </div>
          </div>
        ),
      )}
      <FormError error={remove.error} />
    </div>
  );
}

/** Capital line: accounts + assets − liens, or an honest "unknown" while no balance is entered. */
export function CapitalLine() {
  const cap = useQuery(q.capital);
  const c = cap.data;
  // with no property the figure is the accounts listed above, said twice
  if (!c || (!c.assets && !c.liens)) return null;
  return (
    <p className="nav-small">
      <strong>{t.capital}:</strong>{" "}
      {c.total === null
        ? t.capitalUnknown
        : `${money(c.total)} (${t.capitalLine(money(c.accounts ?? 0), money(c.assets), money(c.liens))})`}
    </p>
  );
}

export function AssetsPanel({
  assets,
  today,
  notify,
}: {
  assets: Asset[];
  today: string;
  notify: (m: string) => void;
}) {
  const [adding, setAdding] = useState(false);
  return (
    <Panel anchor="assets" title={t.title}>
      {assets.length ? (
        <AssetRows assets={assets} today={today} notify={notify} />
      ) : (
        !adding && <Missing>{t.empty}</Missing>
      )}
      {adding ? (
        <AssetForm
          today={today}
          notify={notify}
          onSaved={() => setAdding(false)}
          onCancel={() => setAdding(false)}
        />
      ) : (
        <button className="nav-secondary" onClick={() => setAdding(true)}>
          <Plus size={16} /> {t.add}
        </button>
      )}
      <CapitalLine />
    </Panel>
  );
}
