import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { Account } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { FormError } from "@/features/forms/forms";
import { useWrite } from "@/shared/ui/hooks";

const t = ru.savings;

/** Top-ups of a «накопительный» account are always spending, so it only says so. A deposit has the choice, unless a
 * goal is linked to it: putting money there is never spending. */
export function CountTopups({
  a,
  forGoal = false,
  notify,
}: {
  a: Account;
  forGoal?: boolean;
  notify: (m: string) => void;
}) {
  const save = useWrite(
    (countTopups: boolean) => api.updateAccount(a.id, { countTopups }),
    () => notify(ru.crud.saved),
  );
  if (a.kind === "savings") return <p className="nav-small">{t.always}</p>;
  if (a.kind !== "deposit" || forGoal) return null;
  return (
    <div className="nav-small">
      <label className="nav-checkbox">
        <input
          type="checkbox"
          checked={!!a.countTopups}
          disabled={save.isPending}
          onChange={(e) => save.mutate(e.target.checked)}
          aria-label={`${t.count}: ${a.name}`}
        />
        {t.count}
      </label>
      {a.countTopups && <p className="nav-small">{t.countHint}</p>}
      <FormError error={save.error} />
    </div>
  );
}

/** Masks of descriptions that are top-ups of savings, for deposits that are not accounts here. */
export function SavingsMasks({ notify }: { notify: (m: string) => void }) {
  const list = useQuery(q.savingsMasks);
  const [pattern, setPattern] = useState("");
  const add = useWrite(
    (p: string) => api.addSavingsMask(p),
    () => {
      setPattern("");
      notify(ru.crud.saved);
    },
  );
  const remove = useWrite(
    (id: string) => api.deleteSavingsMask(id),
    () => notify(ru.crud.deleted),
  );
  return (
    <details className="nav-small">
      <summary>{t.title}</summary>
      <p className="nav-small">{t.hint}</p>
      {list.data?.map((x) => (
        <p className="nav-small" key={x.id}>
          <strong>{x.pattern}</strong> · {t.found(x.operations)}{" "}
          <button
            type="button"
            className="nav-text-button"
            disabled={remove.isPending}
            onClick={() => remove.mutate(x.id)}
          >
            {t.remove}
          </button>
        </p>
      ))}
      <form
        className="nav-actions"
        onSubmit={(e) => {
          e.preventDefault();
          if (pattern.trim()) add.mutate(pattern.trim());
        }}
      >
        <label className="nav-field">
          {t.mask}
          <input
            value={pattern}
            maxLength={200}
            placeholder={t.placeholder}
            onChange={(e) => setPattern(e.target.value)}
          />
        </label>
        <button className="nav-secondary" disabled={add.isPending || !pattern.trim()}>
          {t.add}
        </button>
      </form>
      <FormError error={list.error || add.error || remove.error} />
    </details>
  );
}
