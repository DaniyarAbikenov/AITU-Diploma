import { useState, type ReactNode } from "react";
import { DialogActions } from "@/shared/ui/dialog";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { Account, AccountDeleteChoice } from "@/shared/api/types";
import { bankName, ru } from "@/shared/i18n/ru";
import { FormError, Shell } from "@/features/forms/forms";
import { accountLabel } from "@/entities/account/account-label";
import { useWrite } from "@/shared/ui/hooks";
import { Select } from "@/shared/ui/select";

const t = ru.accountDelete;
type Way = "detach" | "move" | "delete";

/**
 * Deleting an account. With no operations it is one confirmation. With operations the person chooses what happens
 * to them: keep them without an account, move them to another account of the same currency, or delete them with
 * the account (then the number of operations has to be typed in).
 */
export function AccountDeleteDialog({
  account: a,
  accounts,
  open,
  onClose,
  onDeleted,
}: {
  account: Account;
  accounts: Account[];
  open: boolean;
  onClose: () => void;
  onDeleted: (message: string) => void;
}) {
  const usage = useQuery({
    queryKey: ["accountUsage", a.id],
    queryFn: () => api.accountUsage(a.id),
    enabled: open,
    gcTime: 0,
  });
  const targets = accounts.filter((x) => x.id !== a.id && x.currency === a.currency);
  const [way, setWay] = useState<Way | null>(null),
    [moveTo, setMoveTo] = useState(""),
    [typed, setTyped] = useState("");
  const n = usage.data?.operations ?? 0;
  const target = moveTo || targets[0]?.id || "";
  const remove = useWrite(
    (c?: AccountDeleteChoice) => api.removeAccount(a.id, c),
    (r) => {
      onDeleted(t.done(r.operations, r.mode));
      onClose();
    },
  );
  const ready =
    usage.isSuccess &&
    (n === 0 ||
      way === "detach" ||
      (way === "move" && !!target) ||
      (way === "delete" && typed.trim() === String(n)));
  const submit = () => {
    if (!ready) return;
    if (n === 0) return remove.mutate(undefined);
    if (way === "detach") remove.mutate({ operations: "detach" });
    else if (way === "move") remove.mutate({ operations: "move", moveTo: target });
    else if (way === "delete") remove.mutate({ operations: "delete", confirmCount: n });
  };
  const extra = usage.data ? t.also(usage.data) : "";
  return (
    <Shell open={open} title={t.title(a.name)} hint={t.hint} onClose={onClose}>
      <form
        className="nav-form"
        aria-label={t.title(a.name)}
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <p className="nav-small">
          {bankName(a.bank)} · {a.name}
        </p>
        {usage.isPending && <p className="nav-small">{t.loading}</p>}
        <FormError error={usage.error} />
        {usage.isSuccess && n === 0 && <p className="nav-small">{t.empty}</p>}
        {usage.isSuccess && n > 0 && (
          <fieldset className="nav-delete-choices">
            <legend className="nav-small">
              <strong>{t.has(n)}</strong>
              {extra && <> {extra}</>}
            </legend>
            <Choice
              way="detach"
              current={way}
              onPick={setWay}
              title={t.detach}
              text={t.detachText}
            />
            <Choice way="move" current={way} onPick={setWay} title={t.move} text={t.moveText}>
              {targets.length ? (
                <label className="nav-field">
                  {t.moveTo}
                  <Select value={target} onChange={(e) => setMoveTo(e.target.value)}>
                    {targets.map((x) => (
                      <option key={x.id} value={x.id}>
                        {accountLabel(x)}
                      </option>
                    ))}
                  </Select>
                </label>
              ) : (
                <span className="nav-error" role="alert">
                  {t.moveNone}
                </span>
              )}
            </Choice>
            <Choice
              way="delete"
              current={way}
              onPick={setWay}
              title={t.purge}
              text={t.purgeText}
              danger
            >
              <label className="nav-field">
                {t.confirmLabel(n)}
                <input
                  inputMode="numeric"
                  autoComplete="off"
                  value={typed}
                  placeholder={t.confirmHint}
                  aria-invalid={typed !== "" && typed.trim() !== String(n)}
                  onChange={(e) => setTyped(e.target.value.replace(/\D/g, ""))}
                />
                {typed !== "" && typed.trim() !== String(n) && (
                  <span className="nav-error">{t.confirmWrong}</span>
                )}
              </label>
            </Choice>
          </fieldset>
        )}
        <FormError error={remove.error} />
        <DialogActions>
          <button className="nav-primary" disabled={!ready || remove.isPending}>
            {t.submit}
          </button>
          <button type="button" className="nav-secondary" onClick={onClose}>
            {t.cancel}
          </button>
        </DialogActions>
      </form>
    </Shell>
  );
}

/** One way to treat the operations: a radio with its explanation; the extra fields appear only while it is picked. */
function Choice({
  way,
  current,
  onPick,
  title,
  text,
  danger,
  children,
}: {
  way: Way;
  current: Way | null;
  onPick: (w: Way) => void;
  title: string;
  text: string;
  danger?: boolean;
  children?: ReactNode;
}) {
  const on = current === way;
  return (
    <div className={`nav-delete-choice${danger ? " is-danger" : ""}`} data-on={on}>
      <input
        type="radio"
        name="way"
        id={`way-${way}`}
        checked={on}
        onChange={() => onPick(way)}
        aria-describedby={`way-${way}-text`}
      />
      <label htmlFor={`way-${way}`}>
        <strong>{title}</strong>
      </label>
      <span className="nav-small" id={`way-${way}-text`}>
        {text}
      </span>
      {on && children}
    </div>
  );
}
