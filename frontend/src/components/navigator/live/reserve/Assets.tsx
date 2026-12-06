import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/api/client";
import type { Asset, AssetIn, AssetType } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { todayIn } from "@/lib/safe-to-spend";
import { money } from "../../model";
import { NumberRef } from "../../explain/NumberRef";
import { Panel } from "../../shared";
import { FormError, Shell } from "../forms";
import { confirmed, useWrite } from "../hooks";

const t = ru.reserve.assets;
const months = ru.reserve.months;
const TYPES = Object.keys(t.types) as AssetType[];
const num = (v: FormDataEntryValue | null) =>
  v === null || String(v).trim() === "" ? null : Number(v);

function AssetDialog({
  current,
  onClose,
  notify,
}: {
  current: Asset | null;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const save = useWrite(
    (f: FormData): Promise<unknown> => {
      const body: AssetIn = {
        type: String(f.get("type")) as AssetType,
        name: String(f.get("name") ?? "").trim(),
        value: Number(f.get("value")),
        valuedOn: String(f.get("valuedOn")),
        income: num(f.get("income")),
        encumbrance: num(f.get("encumbrance")) ?? 0,
      };
      return current ? api.updateAsset(current.id, body) : api.addAsset(body);
    },
    () => {
      onClose();
      notify(t.saved);
    },
  );
  return (
    <Shell open title={current ? t.edit : t.add} hint={t.hint} onClose={onClose}>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <label className="nav-field">
          {t.type}
          <select name="type" defaultValue={current?.type ?? "realty"}>
            {TYPES.map((k) => (
              <option key={k} value={k}>
                {t.types[k]}
              </option>
            ))}
          </select>
        </label>
        <label className="nav-field">
          {t.name}
          <input name="name" required maxLength={200} defaultValue={current?.name ?? ""} />
        </label>
        <label className="nav-field">
          {t.value}
          <input
            name="value"
            type="number"
            required
            min={1}
            step={1}
            defaultValue={current?.value ?? ""}
          />
        </label>
        <label className="nav-field">
          {t.valuedOn}
          <input
            name="valuedOn"
            type="date"
            required
            defaultValue={current?.valuedOn ?? todayIn()}
          />
        </label>
        <label className="nav-field">
          {t.income}
          <input
            name="income"
            type="number"
            min={0}
            step={1}
            defaultValue={current?.income ?? ""}
          />
        </label>
        <label className="nav-field">
          {t.encumbrance}
          <input
            name="encumbrance"
            type="number"
            min={0}
            step={1}
            defaultValue={current?.encumbrance ?? 0}
          />
        </label>
        <FormError error={save.error} />
        <div className="nav-actions">
          <button className="nav-primary" disabled={save.isPending}>
            {ru.common.save}
          </button>
          <button type="button" className="nav-secondary" onClick={onClose}>
            {ru.common.cancel}
          </button>
        </div>
      </form>
    </Shell>
  );
}

/** Property: the entries, how fast and at what price each really sells, and what else could be done with it. */
export function Assets({ notify }: { notify: (m: string) => void }) {
  const list = useQuery(q.assets);
  const opt = useQuery(q.assetOptions);
  const [editing, setEditing] = useState<Asset | "new" | null>(null);
  const remove = useWrite(
    (id: string) => api.deleteAsset(id),
    () => notify(ru.crud.saved),
  );
  const items = list.data ?? [];
  const byId = new Map((opt.data?.assets ?? []).map((a) => [a.id, a]));
  return (
    <Panel
      title={t.title}
      action={
        <button className="nav-secondary" onClick={() => setEditing("new")}>
          {t.add}
        </button>
      }
    >
      <p className="nav-small">{t.lead}</p>
      {list.isError && (
        <p className="nav-error" role="alert">
          {list.error.message}
        </p>
      )}
      {list.data && items.length === 0 && <p className="nav-small">{t.empty}</p>}
      {items.map((a) => {
        const row = byId.get(a.id);
        return (
          <article className="rs-asset" key={a.id} aria-label={a.name}>
            <div className="nav-live-row">
              <div>
                <strong>{a.name}</strong> · {t.types[a.type]}
                <p className="nav-small">
                  {money(a.value)}, {t.valued(formatDate(a.valuedOn, true))}
                  {a.encumbrance > 0 && `, ${t.encumbered(money(a.encumbrance))}`}{" "}
                  {row?.stale && <span className="nav-pill warn">{t.stale}</span>}
                </p>
                {row && (
                  <p className="nav-small">
                    <NumberRef id="asset_net" refId={a.id}>
                      {t.net(money(row.net))}
                    </NumberRef>
                    {" · "}
                    {t.sale(
                      `${row.daysMin}–${row.daysMax}`,
                      `${row.discountPctMin}–${row.discountPctMax}%`,
                    )}
                  </p>
                )}
              </div>
              <div className="nav-actions">
                <button className="nav-text-button" onClick={() => setEditing(a)}>
                  {t.edit}
                </button>
                <button
                  className="nav-text-button"
                  disabled={remove.isPending}
                  onClick={() => confirmed(t.confirmDelete(a.name)) && remove.mutate(a.id)}
                >
                  {t.delete}
                </button>
              </div>
            </div>
            {row && row.variants.length > 0 && (
              <details>
                <summary>{t.variants}</summary>
                {row.variants.map((v) => (
                  <div className="rs-variant" key={v.id}>
                    <h4>{v.title}</h4>
                    <p className="nav-small">
                      {v.oneOff && t.oneOff(money(v.oneOff.low), money(v.oneOff.high))}
                      {v.monthly && t.monthly(money(v.monthly.low), money(v.monthly.high))}
                      {v.cushionMonthsAfter !== null &&
                        ` · ${t.after(months(v.cushionMonthsAfter))}`}
                    </p>
                    <p className="nav-small">{t.assumptions}:</p>
                    <ul className="rs-list">
                      {v.assumptions.map((x) => (
                        <li key={x}>{x}</li>
                      ))}
                    </ul>
                    <p className="nav-small">{t.check}:</p>
                    <ul className="rs-list">
                      {v.check.map((x) => (
                        <li key={x}>{x}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </details>
            )}
          </article>
        );
      })}
      {opt.data?.notes.map((n) => (
        <p className="nav-small" key={n}>
          {n}
        </p>
      ))}
      {opt.data?.status === "temporary" && <p className="nav-small">{ru.reserve.temporary}</p>}
      {editing && (
        <AssetDialog
          key={editing === "new" ? "new" : editing.id}
          current={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          notify={notify}
        />
      )}
    </Panel>
  );
}
