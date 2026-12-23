import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { Dream } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { askConfirm } from "@/shared/ui/confirm-dialog";
import { Select } from "@/shared/ui/select";
import { formatMonth } from "@/shared/lib/navigator-live";
import { money } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms";

const t = ru.dream;

/** The range of a month: one month when both ends meet, «X — Y» otherwise, a word when there is no pace. */
export function rangeWords(from: string | null | undefined, to: string | null | undefined): string {
  if (!from) return t.noDate;
  if (!to) return t.since(formatMonth(from));
  return from === to ? formatMonth(from) : t.between(formatMonth(from), formatMonth(to));
}

/** Dreams: a wish with the person's own «зачем» and stages that are ordinary goals, with a timeline of dates. The
 * dates are the goals' own (server: services/dreams.py); the screen only names them. */
export function DreamsPanel({
  goals,
  notify,
}: {
  goals: { id: string; name: string }[];
  notify: (m: string) => void;
}) {
  const qc = useQueryClient();
  const dreams = useQuery(q.dreams);
  const [creating, setCreating] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["dreams"] });
  const items = dreams.data ?? [];
  const taken = new Set(items.flatMap((d) => d.stages.map((s) => s.goalId)));
  const free = goals.filter((g) => !taken.has(g.id));
  if (dreams.isPending) return null;
  return (
    <Panel
      title={t.title}
      anchor="dreams"
      action={
        <button className="nav-secondary" onClick={() => setCreating(true)}>
          <Plus size={16} /> {t.add}
        </button>
      }
    >
      {creating && (
        <DreamForm
          onDone={() => {
            setCreating(false);
            refresh();
            notify(t.saved);
          }}
          onCancel={() => setCreating(false)}
        />
      )}
      {!items.length && !creating && (
        <Missing action={t.add} onAction={() => setCreating(true)}>
          {t.empty}
        </Missing>
      )}
      {items.map((d) => (
        <DreamCard key={d.id} dream={d} free={free} onChange={refresh} notify={notify} />
      ))}
    </Panel>
  );
}

function DreamForm({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const add = useMutation({ mutationFn: api.addDream, onSuccess: onDone });
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        add.mutate({
          name: String(f.get("name")).trim(),
          why: String(f.get("why") ?? "").trim() || null,
        });
      }}
    >
      <label className="nav-field">
        {t.name}
        <input name="name" required maxLength={200} placeholder={t.namePlaceholder} />
      </label>
      <label className="nav-field">
        {t.why}
        <input name="why" maxLength={140} placeholder={t.whyPlaceholder} />
        <span className="nav-small">{t.whyHint}</span>
      </label>
      <div className="nav-actions">
        <button className="nav-primary" disabled={add.isPending}>
          {ru.common.save}
        </button>
        <button type="button" className="nav-secondary" onClick={onCancel}>
          {ru.common.cancel}
        </button>
      </div>
      <FormError error={add.error} />
    </form>
  );
}

function DreamCard({
  dream: d,
  free,
  onChange,
  notify,
}: {
  dream: Dream;
  free: { id: string; name: string }[];
  onChange: () => void;
  notify: (m: string) => void;
}) {
  const attach = useMutation({
    mutationFn: (goalId: string) => api.addDreamStage(d.id, goalId),
    onSuccess: onChange,
    onError: (e: Error) => notify(e.message),
  });
  const detach = useMutation({
    mutationFn: (goalId: string) => api.removeDreamStage(d.id, goalId),
    onSuccess: onChange,
  });
  const remove = useMutation({ mutationFn: () => api.deleteDream(d.id), onSuccess: onChange });
  return (
    <section className="nav-dream" aria-label={d.name}>
      <h3>{d.name}</h3>
      {d.why && <p className="nv-goal-why">«{d.why}»</p>}
      <p className="nav-small">
        {d.reached
          ? t.reached
          : d.stages.length
            ? t.overall(rangeWords(d.etaFrom, d.etaTo))
            : t.noStages}
      </p>
      {!!d.stages.length && (
        <ol className="nav-timeline">
          {d.stages.map((s) => (
            <li key={s.goalId}>
              <strong>
                {s.stage}. {s.name}
              </strong>
              <span className="nav-small">
                {s.reached
                  ? ` · ${t.done}`
                  : ` · ${money(s.saved)} ${t.of} ${money(s.target)} · ${rangeWords(s.etaFrom, s.etaTo)}`}
              </span>
              <button
                className="nav-text-button"
                disabled={detach.isPending}
                onClick={() => detach.mutate(s.goalId)}
              >
                {t.removeStage}
              </button>
            </li>
          ))}
        </ol>
      )}
      {!!d.stages.length && !d.reached && <p className="nav-small">{t.rangeNote}</p>}
      <div className="nav-actions">
        {free.length > 0 ? (
          <Select
            aria-label={t.addStage}
            value=""
            disabled={attach.isPending}
            onChange={(e) => e.target.value && attach.mutate(e.target.value)}
          >
            <option value="" disabled>
              {t.addStage}
            </option>
            {free.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </Select>
        ) : (
          <span className="nav-small">{t.noFreeGoals}</span>
        )}
        <button
          className="nav-text-button"
          onClick={async () => {
            if (await askConfirm(t.deleteConfirm(d.name))) remove.mutate();
          }}
        >
          <Trash2 size={14} /> {ru.common.delete}
        </button>
      </div>
      <FormError error={attach.error ?? detach.error ?? remove.error} />
    </section>
  );
}
