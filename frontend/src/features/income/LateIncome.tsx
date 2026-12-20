import { useState } from "react";
import { api } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { DateInput } from "@/shared/ui/date-input";
import { DialogActions } from "@/shared/ui/dialog";
import { formatDay } from "@/shared/lib/navigator-live";
import { addDays } from "@/shared/lib/safe-to-spend";
import { FormError, Shell } from "@/features/forms/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";

const t = ru.live.home.late;
export type Payout = { id: string; name: string; date: string; amount: number };

type Props = {
  item: Payout;
  asOf: string;
  /** Opens the window that links the operation or adds one. */
  onArrived: () => void;
  notify: (m: string) => void;
};

/** A payout that did not come: the user says what happened, the app never decides it. */
export function LateAnswers({ item, asOf, onArrived, notify }: Props) {
  const end = useWrite(
    () => api.answerLate(item.id, { period: item.date, answer: "ended" }),
    () => notify(t.ended),
  );
  return (
    <div className="nav-actions">
      <button type="button" className="nav-secondary" onClick={onArrived}>
        {t.arrived}
      </button>
      <DelayButton item={item} asOf={asOf} notify={notify} />
      <button
        type="button"
        className="nav-text-button"
        disabled={end.isPending}
        onClick={async () => (await confirmed(t.endConfirm(item.name))) && end.mutate(undefined)}
      >
        {t.end}
      </button>
      <FormError error={end.error} />
    </div>
  );
}

export function DelayButton({ item, asOf, notify }: Omit<Props, "onArrived">) {
  const [open, setOpen] = useState(false);
  const [date, setDate] = useState("");
  const save = useWrite(
    () => api.answerLate(item.id, { period: item.date, answer: "delayed", until: date }),
    () => {
      setOpen(false);
      notify(t.delayed);
    },
  );
  const first = addDays(asOf, 1),
    last = addDays(asOf, 31);
  return (
    <>
      <button type="button" className="nav-secondary" onClick={() => setOpen(true)}>
        {t.delay}
      </button>
      <Shell
        open={open}
        title={t.delayTitle(item.name)}
        hint={t.delayHint}
        onClose={() => setOpen(false)}
      >
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(undefined);
          }}
        >
          <label className="nav-field">
            {t.newDate}
            <DateInput required min={first} max={last} value={date} onValueChange={setDate} />
          </label>
          {date && (
            <p className="nav-small" role="status">
              {t.effect(formatDay(addDays(date, -1)))}
            </p>
          )}
          <DialogActions>
            <button
              className="nav-primary"
              disabled={save.isPending || date < first || date > last}
            >
              {ru.common.save}
            </button>
            <FormError error={save.error} />
          </DialogActions>
        </form>
      </Shell>
    </>
  );
}
