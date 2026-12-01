import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/api/client";
import type { MatchPreview, MatchRule, Obligation } from "@/api/types";
import { ru } from "@/i18n/ru";
import { formatDay, formatMonth } from "@/lib/navigator-live";
import { maskTooShort } from "@/lib/match-mask";
import { moneyIn } from "../model";
import { FormError } from "./forms";
import { confirmed, useWrite } from "./hooks";

const t = ru.match;
const SHOWN = 8;

/** Live search by the typed mask: what it would link, before saving. */
function Preview({ pattern, obligationId }: { pattern: string; obligationId: string }) {
  const [result, setResult] = useState<MatchPreview | null>(null);
  const short = maskTooShort(pattern);
  useEffect(() => {
    if (short) return;
    let alive = true;
    const timer = setTimeout(() => {
      api
        .matchPreview(pattern, obligationId)
        .then((r) => alive && setResult(r))
        .catch(
          (e: Error) => alive && setResult({ error: e.message, total: 0, skipped: 0, items: [] }),
        );
    }, 300);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [pattern, obligationId, short]);
  if (!pattern.trim()) return null;
  if (short) return <p className="nav-small">{t.tooShort}</p>;
  if (!result) return <p className="nav-small">{ru.common.loading}</p>;
  if (result.error) return <p className="nav-error">{result.error}</p>;
  return (
    <div role="status" aria-live="polite">
      <p className="nav-small">
        {result.total ? t.found(result.total) : t.foundNone}
        {result.skipped > 0 && ` ${t.skipped(result.skipped)}`}
      </p>
      {result.items.slice(0, SHOWN).map((x) => (
        <p className="nav-small" key={x.transactionId}>
          {formatDay(x.date)} · {x.merchant} · {moneyIn(Math.abs(x.amount), x.currency)}
          {x.linkedTo && <> · {t.taken(x.linkedTo)}</>}
        </p>
      ))}
      {result.total > SHOWN && <p className="nav-small">{t.more(result.total - SHOWN)}</p>}
    </div>
  );
}

function MaskForm({
  obligationId,
  rule,
  onDone,
  notify,
}: {
  obligationId: string;
  rule?: MatchRule;
  onDone?: () => void;
  notify: (m: string) => void;
}) {
  const [pattern, setPattern] = useState(rule?.pattern ?? "");
  const save = useWrite(
    (value: string) =>
      rule
        ? api.updateMatchRule(obligationId, rule.id, value)
        : api.addMatchRule(obligationId, value),
    () => {
      notify(ru.crud.saved);
      if (!rule) setPattern("");
      onDone?.();
    },
  );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(pattern);
      }}
    >
      <label className="nav-field">
        {rule ? t.edit : t.mask}
        <input
          value={pattern}
          maxLength={200}
          placeholder={t.placeholder}
          onChange={(e) => setPattern(e.target.value)}
        />
      </label>
      <Preview pattern={pattern} obligationId={obligationId} />
      <div className="nav-actions">
        <button className="nav-secondary" disabled={save.isPending || maskTooShort(pattern)}>
          {rule ? ru.common.save : t.add}
        </button>
        {rule && (
          <button type="button" className="nav-text-button" onClick={onDone}>
            {ru.common.cancel}
          </button>
        )}
      </div>
      <FormError error={save.error} />
    </form>
  );
}

function Payments({ id, notify }: { id: string; notify: (m: string) => void }) {
  const list = useQuery(q.obligationPayments(id));
  const [all, setAll] = useState(false);
  const decide = useWrite(
    ({ tx, reject }: { tx: string; reject: boolean }) => api.decideMatch(id, tx, reject),
    () => notify(ru.crud.saved),
  );
  if (list.isPending) return <p className="nav-small">{ru.common.loading}</p>;
  if (list.isError) return <FormError error={list.error} />;
  if (!list.data.length) return <p className="nav-small">{t.noPayments}</p>;
  const rows = all ? list.data : list.data.slice(0, SHOWN);
  return (
    <>
      {rows.map((x) => (
        <div className="nav-actions" key={x.transactionId}>
          <span className="nav-small">
            {formatDay(x.date)} · {x.merchant} · {moneyIn(Math.abs(x.amount), x.currency)} ·{" "}
            {x.rejected ? t.rejected : t.forMonth(formatMonth(x.month))}
          </span>
          <button
            className="nav-text-button"
            style={{ whiteSpace: "nowrap" }}
            disabled={decide.isPending}
            onClick={() => decide.mutate({ tx: x.transactionId, reject: !x.rejected })}
          >
            {x.rejected ? t.restore : t.reject}
          </button>
        </div>
      ))}
      {list.data.length > SHOWN && !all && (
        <button className="nav-text-button" onClick={() => setAll(true)}>
          {t.showAll(list.data.length)}
        </button>
      )}
      <FormError error={decide.error} />
    </>
  );
}

/** Masks of one payment and the operations they link, inside its card. */
export function MatchRules({
  obligation: o,
  notify,
}: {
  obligation: Obligation;
  notify: (m: string) => void;
}) {
  const [open, setOpen] = useState(false),
    [editing, setEditing] = useState<string | null>(null);
  const rules = o.matchRules ?? [];
  const remove = useWrite(
    (id: string) => api.deleteMatchRule(o.id, id),
    () => notify(ru.crud.deleted),
  );
  return (
    <details className="nav-small" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{t.title(rules.length)}</summary>
      {open && (
        <>
          <p className="nav-small">{t.hint}</p>
          {rules.map((r) =>
            editing === r.id ? (
              <MaskForm
                key={r.id}
                obligationId={o.id}
                rule={r}
                onDone={() => setEditing(null)}
                notify={notify}
              />
            ) : (
              <div className="nav-actions" key={r.id}>
                <span>
                  <strong>{r.pattern}</strong> · {t.linked(r.operations)}
                </span>
                <button className="nav-text-button" onClick={() => setEditing(r.id)}>
                  {t.change}
                </button>
                <button
                  className="nav-text-button"
                  disabled={remove.isPending}
                  onClick={() => confirmed(t.deleteConfirm(r.pattern)) && remove.mutate(r.id)}
                >
                  {t.remove}
                </button>
              </div>
            ),
          )}
          <FormError error={remove.error} />
          <MaskForm obligationId={o.id} notify={notify} />
          {rules.length > 0 && (
            <>
              <strong>{t.payments}</strong>
              <Payments id={o.id} notify={notify} />
            </>
          )}
        </>
      )}
    </details>
  );
}
