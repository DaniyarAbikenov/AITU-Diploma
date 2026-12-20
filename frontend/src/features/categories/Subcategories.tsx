import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { Category, SubCard, SubChip, SubLine, Subcategory } from "@/shared/api/types";
import { DialogActions } from "@/shared/ui/dialog";
import { ru } from "@/shared/i18n/ru";
import { formatMoney } from "@/shared/lib/format";
import {
  nextLevel,
  percentText,
  quickSums,
  ticketChips,
  type Levels,
} from "@/shared/lib/subcategories";
import { NumberRef } from "@/entities/explain/NumberRef";
import { FormError, Shell } from "@/features/forms/forms";
import { confirmed, useWrite } from "@/shared/ui/hooks";
import "./subcategories.css";

const t = ru.subs;

/** Money that is not spending on something: no subcategories there. */
export const SUBLESS = ["income", "transfers", "savings", "other"];

/** One line of the breakdown: solid from data, striped with «~» from answers, grey dotted from typical shares. */
export function BreakdownBar({ line }: { line: Pick<SubLine, "share" | "source"> }) {
  return (
    <span className="nv-sub-bar" aria-hidden="true">
      <span
        className={`nv-sub-fill ${line.source}`}
        style={{ width: `${Math.round(Math.min(line.share, 1) * 100)}%` }}
      />
    </span>
  );
}

/** The window of one category: what is inside, how we know it, and the question that would make it clearer. */
export function CategorySheet({
  category,
  onClose,
  notify,
}: {
  category: Category | null;
  onClose: () => void;
  notify: (m: string) => void;
}) {
  const [asking, setAsking] = useState(false);
  return (
    <Shell
      open={!!category}
      title={category ? category.name : ""}
      onClose={() => {
        setAsking(false);
        onClose();
      }}
    >
      {category &&
        (asking ? (
          <Survey category={category.id} onDone={() => setAsking(false)} notify={notify} />
        ) : (
          <Breakdown category={category} onAsk={() => setAsking(true)} notify={notify} />
        ))}
    </Shell>
  );
}

function Breakdown({
  category,
  onAsk,
  notify,
}: {
  category: Category;
  onAsk: () => void;
  notify: (m: string) => void;
}) {
  const data = useQuery(q.subBreakdown(category.id));
  const notThis = useWrite(
    (subId: string) => api.subNotThis(category.id, subId),
    () => notify(ru.crud.saved),
  );
  const b = data.data;
  if (data.error) return <FormError error={data.error} />;
  if (!b) return <p className="nav-small">{ru.common.loading}</p>;
  if (!b.hasSubcategories)
    return (
      <>
        <p className="nav-small">{t.addFirst}</p>
        <AddOwn category={category} notify={notify} />
      </>
    );
  if (!b.lines.length) return <p className="nav-small">{t.empty}</p>;
  const top = b.lines.find((x) => x.subId === b.top);
  return (
    <div className="nv-sub">
      <p>
        <NumberRef id="subcategory_breakdown" refId={category.id}>
          {t.perMonth(formatMoney(Math.round(b.monthly)))}
        </NumberRef>
      </p>
      {top ? (
        <div className="nv-sub-top">
          <p className="nav-small">{t.topLabel}</p>
          <p>
            <strong>
              {top.emoji} {top.label} · {percentText(top)}
            </strong>
          </p>
          <p className="nav-small">
            {t.about(formatMoney(Math.round(top.amount)))} · {t.source[top.source]}
          </p>
        </div>
      ) : (
        <div className="nv-sub-top">
          <p>{t.unclear}</p>
          <button type="button" className="nav-secondary" onClick={onAsk}>
            {t.askOne}
          </button>
        </div>
      )}
      <ul className="nv-sub-lines">
        {b.lines.map((x) => (
          <li key={x.subId}>
            <div className="nv-sub-head">
              <span>
                {x.emoji} {x.label} <small>{t.source[x.source]}</small>
              </span>
              <strong>{percentText(x)}</strong>
            </div>
            <BreakdownBar line={x} />
            <p className="nav-small">
              {[
                t.about(formatMoney(Math.round(x.amount))),
                x.visits && x.ticket ? t.visits(x.visits, formatMoney(Math.round(x.ticket))) : null,
                x.places.length ? x.places.join(", ") : null,
                x.source === "typical" ? t.typicalNote : null,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {x.source !== "data" && (
              <button
                type="button"
                className="nav-text-button"
                aria-label={t.notThisFor(x.label)}
                disabled={notThis.isPending}
                onClick={() => notThis.mutate(x.subId)}
              >
                {t.notThis}
              </button>
            )}
          </li>
        ))}
        {b.restShare >= 0.005 && (
          <li className="nv-sub-head">
            <span>{t.rest}</span>
            <span>~{Math.round(b.restShare * 100)}%</span>
          </li>
        )}
      </ul>
      {b.unknownOps > 0 && <p className="nav-small">{t.unknown(b.unknownOps)}</p>}
      <p className="nav-small">
        {b.answered ? t.estimate : t.estimateNoAnswers}{" "}
        <NumberRef id="subcategory_breakdown" refId={category.id}>
          {t.origin}
        </NumberRef>
      </p>
      <FormError error={notThis.error} />
      <DialogActions>
        <button type="button" className="nav-primary" onClick={onAsk}>
          {t.refine}
        </button>
      </DialogActions>
    </div>
  );
}

function AddOwn({ category, notify }: { category: Category; notify: (m: string) => void }) {
  const [label, setLabel] = useState("");
  const [words, setWords] = useState("");
  const add = useWrite(
    () =>
      api.addSubcategory(
        category.id,
        label.trim(),
        words
          .split(",")
          .map((w) => w.trim())
          .filter(Boolean),
      ),
    () => {
      setLabel("");
      setWords("");
      notify(ru.crud.saved);
    },
  );
  return (
    <form
      className="nav-form"
      onSubmit={(e) => {
        e.preventDefault();
        if (label.trim()) add.mutate(undefined);
      }}
    >
      <label className="nav-field">
        {t.newLabel(category.name)}
        <input value={label} maxLength={24} onChange={(e) => setLabel(e.target.value)} />
      </label>
      <label className="nav-field">
        {t.keywords}
        <input value={words} maxLength={200} onChange={(e) => setWords(e.target.value)} />
      </label>
      <button className="nav-secondary" disabled={add.isPending || !label.trim()}>
        {t.addButton}
      </button>
      <FormError error={add.error} />
    </form>
  );
}

/** The subcategories of one category in the register: hide or bring back, rename and delete own ones, add. */
export function SubcategoryList({
  category,
  items,
  notify,
}: {
  category: Category;
  items: Subcategory[];
  notify: (m: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const change = useWrite(
    (v: { id: string; label?: string; hidden?: boolean }) =>
      api.updateSubcategory(v.id, { label: v.label, hidden: v.hidden }),
    () => {
      setEditing(null);
      notify(ru.crud.saved);
    },
  );
  const remove = useWrite(
    (id: string) => api.deleteSubcategory(id),
    () => notify(ru.crud.deleted),
  );
  return (
    <details onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{t.list(items.filter((x) => !x.hidden).length)}</summary>
      {open && (
        <div className="nv-sub-list">
          {items.map((x) =>
            editing === x.id ? (
              <form
                key={x.id}
                className="nav-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  const label = String(new FormData(e.currentTarget).get("label")).trim();
                  if (label) change.mutate({ id: x.id, label });
                }}
              >
                <label className="nav-field">
                  {t.rename}
                  <input name="label" defaultValue={x.label} maxLength={24} autoFocus />
                </label>
                <button className="nav-secondary">{ru.common.save}</button>
              </form>
            ) : (
              <div className="nv-sub-item" key={x.id}>
                <span>
                  {x.emoji} {x.label}
                  {x.custom && <small> · {t.own}</small>}
                  {x.hidden && <small> · {t.hiddenMark}</small>}
                </span>
                <span className="nv-sub-acts">
                  {x.custom && (
                    <button
                      type="button"
                      className="nav-text-button"
                      aria-label={`${t.rename}: ${x.label}`}
                      onClick={() => setEditing(x.id)}
                    >
                      {t.rename}
                    </button>
                  )}
                  <button
                    type="button"
                    className="nav-text-button"
                    aria-label={`${x.hidden ? t.show : t.hide}: ${x.label}`}
                    onClick={() => change.mutate({ id: x.id, hidden: !x.hidden })}
                  >
                    {x.hidden ? t.show : t.hide}
                  </button>
                  {x.custom && (
                    <button
                      type="button"
                      className="nav-text-button nav-danger"
                      aria-label={`${t.remove}: ${x.label}`}
                      onClick={async () => {
                        if (await confirmed(t.removeConfirm(x.label))) remove.mutate(x.id);
                      }}
                    >
                      {t.remove}
                    </button>
                  )}
                </span>
              </div>
            ),
          )}
          <AddOwn category={category} notify={notify} />
          <FormError error={change.error || remove.error} />
        </div>
      )}
    </details>
  );
}

/** The three optional cards about a category, loaded when asked. */
export function Survey({
  category,
  onDone,
  notify,
}: {
  category: string;
  onDone: () => void;
  notify: (m: string) => void;
}) {
  const card = useQuery(q.subCard(category));
  if (card.error) return <FormError error={card.error} />;
  if (!card.data) return <p className="nav-small">{ru.common.loading}</p>;
  return <SurveyCards card={card.data} onDone={onDone} notify={notify} />;
}

export function SurveyCards({
  card,
  onDone,
  notify,
}: {
  card: SubCard;
  onDone: () => void;
  notify: (m: string) => void;
}) {
  const t2 = t.survey;
  const [step, setStep] = useState<"chips" | "tickets" | "places">("chips");
  const [levels, setLevels] = useState<Levels>(() =>
    Object.fromEntries(card.chips.filter((c) => c.level > 0).map((c) => [c.id, c.level])),
  );
  const [tickets, setTickets] = useState<Record<string, number | null>>(() =>
    Object.fromEntries(card.chips.map((c) => [c.id, c.ticket])),
  );
  const [bound, setBound] = useState<Record<string, string>>({});
  const [all, setAll] = useState(false);
  const [own, setOwn] = useState("");
  const [added, setAdded] = useState<SubChip[]>([]);
  const chips = [...card.chips, ...added];
  const chosen = chips.filter((c) => (levels[c.id] ?? 0) > 0);
  const priced = ticketChips(chips, levels);

  const addOwn = useWrite(
    (label: string) => api.addSubcategory(card.category, label),
    (made) => {
      setOwn("");
      setAdded((list) => [
        ...list,
        {
          id: made.id,
          label: made.label,
          emoji: made.emoji,
          custom: true,
          level: 1,
          ticket: null,
          typical: null,
          hint: null,
        },
      ]);
      setLevels((l) => ({ ...l, [made.id]: 1 }));
    },
  );
  const save = useWrite(
    async () => {
      if (!chosen.length) return api.subSkip(card.category);
      await api.subAnswer(
        card.category,
        chosen.map((c) => ({ subId: c.id, level: levels[c.id]!, ticket: tickets[c.id] ?? null })),
      );
      for (const [merchant, subId] of Object.entries(bound))
        if (subId) await api.bindPlace(merchant, subId);
      return null;
    },
    () => {
      if (chosen.length) notify(t2.saved);
      onDone();
    },
  );
  const forward = () => {
    if (step === "chips" && chosen.length && priced.length) setStep("tickets");
    else if (step !== "places" && chosen.length && card.places.length) setStep("places");
    else save.mutate(undefined);
  };
  const number = step === "chips" ? 1 : step === "tickets" ? 2 : 3;

  return (
    <div className="nv-sub">
      <p className="nav-small">
        {t2.step(number)} · {card.name} · {t.perMonth(formatMoney(Math.round(card.monthly)))}
      </p>
      <h3>{t2.title[step]}</h3>
      {step === "chips" && (
        <>
          <p className="nav-small">{t2.hint}</p>
          <div className="nv-sub-chips">
            {chips.slice(0, all ? chips.length : card.firstChips).map((c) => (
              <button
                type="button"
                key={c.id}
                className="nv-sub-chip"
                aria-pressed={(levels[c.id] ?? 0) > 0}
                aria-label={levels[c.id] === 2 ? `${c.label}, больше всего` : c.label}
                onClick={() => setLevels((l) => nextLevel(l, c.id))}
              >
                {c.emoji} {c.label}
                {levels[c.id] === 2 ? " ★" : ""}
              </button>
            ))}
            {!all && chips.length > card.firstChips && (
              <button type="button" className="nv-sub-chip" onClick={() => setAll(true)}>
                {t2.more}
              </button>
            )}
          </div>
          <form
            className="nv-sub-own"
            onSubmit={(e) => {
              e.preventDefault();
              if (own.trim()) addOwn.mutate(own.trim());
            }}
          >
            <input
              aria-label={t.newLabel(card.name)}
              placeholder={t.addOwn}
              value={own}
              maxLength={24}
              onChange={(e) => setOwn(e.target.value)}
            />
            <button className="nav-text-button" disabled={!own.trim() || addOwn.isPending}>
              {t.addButton}
            </button>
          </form>
          <FormError error={addOwn.error} />
        </>
      )}
      {step === "tickets" &&
        priced.map((c) => (
          <fieldset key={c.id} className="nv-sub-ask">
            <legend>
              {c.emoji} {c.label}
              {levels[c.id] === 2 ? " ★" : ""}
            </legend>
            {c.hint && (
              <p className="nav-small">
                {t2.byStatement(
                  formatMoney(Math.round(c.hint[0]!)),
                  formatMoney(Math.round(c.hint[1]!)),
                )}
              </p>
            )}
            <div className="nv-sub-chips">
              {quickSums(c).map((v) => (
                <button
                  type="button"
                  key={v}
                  className="nv-sub-chip"
                  aria-pressed={tickets[c.id] === v}
                  onClick={() => setTickets((x) => ({ ...x, [c.id]: v }))}
                >
                  {formatMoney(v)}
                </button>
              ))}
              <button
                type="button"
                className="nv-sub-chip"
                aria-pressed={tickets[c.id] == null}
                onClick={() => setTickets((x) => ({ ...x, [c.id]: null }))}
              >
                {t2.dontKnow}
              </button>
            </div>
          </fieldset>
        ))}
      {step === "places" && (
        <>
          {card.places.map((p) => (
            <fieldset key={p.merchant} className="nv-sub-ask">
              <legend>{p.merchant}</legend>
              <div className="nv-sub-chips">
                {chosen.map((c) => (
                  <button
                    type="button"
                    key={c.id}
                    className="nv-sub-chip"
                    aria-pressed={bound[p.merchant] === c.id}
                    onClick={() => setBound((x) => ({ ...x, [p.merchant]: c.id }))}
                  >
                    {c.emoji} {c.label}
                  </button>
                ))}
                <button
                  type="button"
                  className="nv-sub-chip"
                  aria-pressed={!bound[p.merchant]}
                  onClick={() => setBound((x) => ({ ...x, [p.merchant]: "" }))}
                >
                  {t2.none}
                </button>
              </div>
            </fieldset>
          ))}
          <p className="nav-small">{t2.placesHint}</p>
        </>
      )}
      <FormError error={save.error} />
      <DialogActions>
        <button type="button" className="nav-primary" disabled={save.isPending} onClick={forward}>
          {t2.done}
        </button>
        <button
          type="button"
          className="nav-text-button"
          disabled={save.isPending}
          onClick={() => {
            // the first card skipped = the survey skipped; a later one keeps what was already answered
            if (step === "chips") api.subSkip(card.category).then(onDone, onDone);
            else save.mutate(undefined);
          }}
        >
          {t2.skip}
        </button>
      </DialogActions>
    </div>
  );
}

const SESSION_KEY = "navigator.subSurveyShown";
const shownThisSession = () => {
  try {
    return Number(window.sessionStorage.getItem(SESSION_KEY)) || 0;
  } catch {
    return 0;
  }
};

/** The optional plaque in «Операции»: at most one question a day, never in the way. */
export function SurveyPrompt({ notify }: { notify: (m: string) => void }) {
  const [shown] = useState(shownThisSession);
  const next = useQuery(q.subNext(shown));
  const [open, setOpen] = useState<SubCard | null>(null);
  const [closed, setClosed] = useState(false);
  const skip = useWrite(
    (category: string) => api.subSkip(category),
    () => setClosed(true),
  );
  const card = next.data?.card;
  if (!open && (closed || !card)) return null;
  const count = () => {
    try {
      window.sessionStorage.setItem(SESSION_KEY, String(shown + 1));
    } catch {
      /* private mode: the daily limit of the server still holds */
    }
  };
  return (
    <>
      {card && !closed && (
        <div className="nav-note nv-sub-prompt" role="note">
          <p>{t.survey.prompt(card.name)}</p>
          <div className="nav-actions">
            <button
              type="button"
              className="nav-secondary"
              onClick={() => {
                count();
                setOpen(card);
              }}
            >
              {t.survey.answer}
            </button>
            <button
              type="button"
              className="nav-text-button"
              disabled={skip.isPending}
              onClick={() => skip.mutate(card.category)}
            >
              {t.survey.skip}
            </button>
          </div>
        </div>
      )}
      <Shell open={!!open} title={open ? open.name : ""} onClose={() => setOpen(null)}>
        {open && (
          <SurveyCards
            card={open}
            notify={notify}
            onDone={() => {
              setOpen(null);
              setClosed(true);
            }}
          />
        )}
      </Shell>
    </>
  );
}
