import { useState } from "react";
import { DialogActions } from "@/shared/ui/dialog";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { Category } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { useFeature } from "@/shared/lib/features";
import { essentialSwitch } from "@/shared/lib/spend-strategy";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { FormError, Shell } from "@/features/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import { Select } from "@/shared/ui/select";
import { useUrlParam } from "@/shared/routing/url-state";
import { CategorySheet, SUBLESS, SubcategoryList } from "./Subcategories";
import { Loading } from "@/shared/ui/kit";

const t = ru.cats;

/** The register of categories: own ones are added and deleted, any may be renamed, unused ones hidden. */
export function CategoriesPanel({ notify, bare }: { notify: (m: string) => void; bare?: boolean }) {
  const strategy = useFeature("spend_strategy");
  const cats = useQuery(q.categories);
  const [editing, setEditing] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Category | null>(null);
  const [fresh, setFresh] = useState("");
  const add = useWrite(
    (name: string) => api.addCategory(name),
    () => {
      setFresh("");
      notify(ru.crud.saved);
    },
  );
  const change = useWrite(
    (v: { id: string; name?: string | null; hidden?: boolean }) =>
      api.updateCategory(v.id, { name: v.name, hidden: v.hidden }),
    () => {
      setEditing(null);
      notify(ru.crud.saved);
    },
  );
  const flag = useWrite(
    (v: { id: string; essential: boolean | null }) =>
      api.updateCategory(v.id, { essential: v.essential }),
    () => notify(ru.crud.saved),
  );
  const remove = useWrite(
    (v: { id: string; moveTo?: string }) => api.deleteCategory(v.id, v.moveTo),
    () => {
      setRemoving(null);
      notify(ru.crud.deleted);
    },
  );
  const qc = useQueryClient();
  // the open «Что внутри» window lives in the address (?sub=<category>)
  const [sheet, setSheet] = useUrlParam("sub");
  const subs = useQuery(q.subcategories);
  const rows = cats.data ?? [];
  const reorder = useWrite(
    (ids: string[]) => api.reorderCategories(ids),
    (fresh) => {
      qc.setQueryData(["categories"], fresh);
      qc.invalidateQueries({ queryKey: ["categories"] });
      notify(ru.prof.orderSaved);
    },
  );
  const move = (i: number, by: -1 | 1) => {
    const ids = rows.map((x) => x.id);
    [ids[i], ids[i + by]] = [ids[i + by], ids[i]];
    reorder.mutate(ids);
  };
  return (
    <Panel anchor="categories" title={t.title} bare={bare}>
      <form
        className="nav-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (fresh.trim()) add.mutate(fresh.trim());
        }}
      >
        <label className="nav-field">
          {t.newName}
          <input value={fresh} maxLength={80} onChange={(e) => setFresh(e.target.value)} />
        </label>
        <div className="nav-actions">
          <button className="nav-secondary" disabled={add.isPending || !fresh.trim()}>
            {t.add}
          </button>
        </div>
        <FormError error={add.error} />
      </form>
      <details open>
        <summary>{t.list(rows.length)}</summary>
        {cats.isPending ? (
          <Loading rows={2} h={44} />
        ) : !rows.length ? (
          <Missing>{t.empty}</Missing>
        ) : (
          <div className="nav-live-list">
            {rows.map((x, i) => (
              <div className="nav-live-row" key={x.id}>
                <div>
                  <strong>{x.name}</strong>
                  <p className="nav-small">{describe(x)}</p>
                  {!SUBLESS.includes(x.id) && (
                    <SubcategoryList
                      category={x}
                      items={subs.data?.find((g) => g.category === x.id)?.subcategories ?? []}
                      notify={notify}
                    />
                  )}
                </div>
                {editing === x.id ? (
                  <form
                    className="nav-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const name = String(new FormData(e.currentTarget).get("name")).trim();
                      if (name) change.mutate({ id: x.id, name });
                    }}
                  >
                    <label className="nav-field">
                      {t.renameLabel(x.name)}
                      <input name="name" required maxLength={80} defaultValue={x.name} autoFocus />
                    </label>
                    <div className="nav-actions">
                      <button className="nav-primary" disabled={change.isPending}>
                        {ru.common.save}
                      </button>
                      <button
                        type="button"
                        className="nav-text-button"
                        onClick={() => setEditing(null)}
                      >
                        {ru.common.cancel}
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="nav-actions">
                    {!SUBLESS.includes(x.id) && (
                      <button
                        className="nav-text-button"
                        aria-label={ru.subs.insideFor(x.name)}
                        onClick={() => setSheet(x.id)}
                      >
                        {ru.subs.inside}
                      </button>
                    )}
                    <button
                      className="nav-text-button"
                      aria-label={`${ru.prof.moveUp}: ${x.name}`}
                      title={ru.prof.moveUp}
                      disabled={i === 0 || reorder.isPending}
                      onClick={() => move(i, -1)}
                    >
                      <ArrowUp size={14} />
                    </button>
                    <button
                      className="nav-text-button"
                      aria-label={`${ru.prof.moveDown}: ${x.name}`}
                      title={ru.prof.moveDown}
                      disabled={i === rows.length - 1 || reorder.isPending}
                      onClick={() => move(i, 1)}
                    >
                      <ArrowDown size={14} />
                    </button>
                    <button
                      className="nav-text-button"
                      aria-label={`${t.rename}: ${x.name}`}
                      onClick={() => setEditing(x.id)}
                    >
                      {t.rename}
                    </button>
                    {x.builtinName && (
                      <button
                        className="nav-text-button"
                        disabled={change.isPending}
                        onClick={() => change.mutate({ id: x.id, name: null })}
                      >
                        {t.restoreName(x.builtinName)}
                      </button>
                    )}
                    {strategy && !x.hidden && x.id !== "income" && (
                      <button
                        className="nav-text-button"
                        aria-label={`${x.essential ? t.makeOptional : t.makeEssential}: ${x.name}`}
                        title={t.essentialHint}
                        disabled={flag.isPending}
                        onClick={() => flag.mutate({ id: x.id, essential: essentialSwitch(x) })}
                      >
                        {x.essential ? t.makeOptional : t.makeEssential}
                      </button>
                    )}
                    {!x.system && (
                      <button
                        className="nav-text-button"
                        aria-label={`${x.hidden ? t.show : t.hide}: ${x.name}`}
                        disabled={change.isPending}
                        onClick={() => change.mutate({ id: x.id, hidden: !x.hidden })}
                      >
                        {x.hidden ? t.show : t.hide}
                      </button>
                    )}
                    {x.custom && (
                      <button
                        className="nav-text-button nav-danger"
                        aria-label={`${t.remove}: ${x.name}`}
                        disabled={remove.isPending}
                        onClick={async () => {
                          if (x.used) setRemoving(x);
                          else if (await confirmed(t.removeConfirm(x.name)))
                            remove.mutate({ id: x.id });
                        }}
                      >
                        {t.remove}
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </details>
      <CategorySheet
        category={rows.find((x) => x.id === sheet) ?? null}
        onClose={() => setSheet("")}
        notify={notify}
      />
      <FormError error={change.error || reorder.error || (!removing && remove.error) || null} />
      <Shell
        open={!!removing}
        title={removing ? t.removeTitle(removing.name) : ""}
        hint={removing ? t.removeHint(removing.used ?? 0) : ""}
        onClose={() => setRemoving(null)}
      >
        {removing && (
          <form
            className="nav-form"
            onSubmit={(e) => {
              e.preventDefault();
              const moveTo = String(new FormData(e.currentTarget).get("moveTo"));
              remove.mutate({ id: removing.id, moveTo });
            }}
          >
            <label className="nav-field">
              {t.moveTo}
              <Select name="moveTo" defaultValue="other">
                {rows
                  .filter((x) => x.id !== removing.id && (!x.hidden || x.id === "other"))
                  .map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
              </Select>
            </label>
            <DialogActions>
              <button className="nav-primary" disabled={remove.isPending}>
                {t.moveAndRemove}
              </button>
              <button
                type="button"
                className="nav-secondary"
                disabled={change.isPending}
                onClick={() => {
                  change.mutate({ id: removing.id, hidden: true });
                  setRemoving(null);
                }}
              >
                {t.hideInstead}
              </button>
              <FormError error={remove.error} />
            </DialogActions>
          </form>
        )}
      </Shell>
    </Panel>
  );
}

function describe(x: Category) {
  return [
    x.custom ? t.own : t.builtin,
    x.builtinName ? t.was(x.builtinName) : null,
    x.hidden ? t.hidden : null,
    x.id === "income" ? null : x.essential ? t.essential : t.optional,
    x.used ? t.used(x.used) : null,
  ]
    .filter(Boolean)
    .join(" · ");
}
