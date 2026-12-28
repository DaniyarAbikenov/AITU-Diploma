import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { Dream } from "@/shared/api/types";
import { ru } from "@/shared/i18n/ru";
import { askConfirm } from "@/shared/ui/confirm-dialog";
import { Select } from "@/shared/ui/select";
import { formatMonth } from "@/shared/lib/navigator-live";
import { anchorId, objectAnchor } from "@/shared/lib/nav-target";
import { money } from "@/shared/model/model";
import { FormError } from "@/features/forms";

const t = ru.dream;

/** The range of a month: one month when both ends meet, «X — Y» otherwise, a word when there is no pace. */
export function rangeWords(from: string | null | undefined, to: string | null | undefined): string {
  if (!from) return t.noDate;
  if (!to) return t.since(formatMonth(from));
  return from === to ? formatMonth(from) : t.between(formatMonth(from), formatMonth(to));
}

/** A dream is a goal with stages: the list of goals shows it as one row, and its stages (ordinary goals, server:
 * services/dreams.py) only inside that row, so that a stage is listed once and its money is counted once. */
export function useDreams() {
  const dreams = useQuery(q.dreams);
  const items = dreams.data ?? [];
  return {
    items,
    /** Ids of the goals that are stages: the flat list of goals leaves them out. */
    stageIds: new Set(items.flatMap((d) => d.stages.map((s) => s.goalId))),
  };
}

/** What the row shows as its own numbers: the sums of its stages, which are the goals' own saved and target. */
export function dreamTotals(d: Dream) {
  return {
    saved: d.stages.reduce((a, s) => a + s.saved, 0),
    target: d.stages.reduce((a, s) => a + s.target, 0),
  };
}

/** «Главная цель — этапы»: the sentence under the row's name. */
export function dreamNote(d: Dream): string {
  return d.reached
    ? t.reached
    : d.stages.length
      ? t.overall(rangeWords(d.etaFrom, d.etaTo))
      : t.noStages;
}

export function DreamForm({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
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

/** The stages of a goal in order, each with its money and the range of its date. */
export function DreamStages({
  dream: d,
  canInvest,
  onInvest,
}: {
  dream: Dream;
  canInvest: (goalId: string) => boolean;
  onInvest: (goalId: string) => void;
}) {
  const qc = useQueryClient();
  const detach = useMutation({
    mutationFn: (goalId: string) => api.removeDreamStage(d.id, goalId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dreams"] }),
  });
  if (!d.stages.length) return <>{t.noStages}</>;
  return (
    <>
      <ol className="nav-timeline">
        {d.stages.map((s) => (
          <li key={s.goalId} id={anchorId(objectAnchor("goal", s.goalId))}>
            <strong>
              {s.stage}. {s.name}
            </strong>
            <span className="nav-small">
              {s.reached
                ? t.done
                : `${money(s.saved)} ${t.of} ${money(s.target)} · ${rangeWords(s.etaFrom, s.etaTo)}`}
            </span>
            {!s.reached && canInvest(s.goalId) && (
              <button className="nav-text-button" onClick={() => onInvest(s.goalId)}>
                {ru.live.goals.invest}
              </button>
            )}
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
      {!d.reached && <span className="nav-small">{t.rangeNote}</span>}
      <FormError error={detach.error} />
    </>
  );
}

/** Add a goal as the next stage, delete the row (the stages stay as ordinary goals). */
export function DreamActions({
  dream: d,
  free,
  notify,
}: {
  dream: Dream;
  free: { id: string; name: string }[];
  notify: (m: string) => void;
}) {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["dreams"] });
  const attach = useMutation({
    mutationFn: (goalId: string) => api.addDreamStage(d.id, goalId),
    onSuccess: refresh,
    onError: (e: Error) => notify(e.message),
  });
  const remove = useMutation({ mutationFn: () => api.deleteDream(d.id), onSuccess: refresh });
  return (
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
      <FormError error={attach.error ?? remove.error} />
    </div>
  );
}
