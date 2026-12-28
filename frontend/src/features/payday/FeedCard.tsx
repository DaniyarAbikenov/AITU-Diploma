import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { api } from "@/shared/api/client";
import type { Feed, FeedAction, FeedMessage } from "@/shared/api/types";
import { MoneyInput } from "@/shared/ui/money-input";
import { ru } from "@/shared/i18n/ru";
import { formatMoney } from "@/shared/lib/format";
import { feedWords } from "@/shared/lib/savings-feed";
import { FormError } from "@/features/forms";
import { useWrite } from "@/shared/ui/hooks";
import { QUICK_FEED_ACTIONS } from "@/shared/lib/optimistic-read";
import { quickFeed } from "./quick-feed";

const t = ru.nudges;

/** One message of the savings stream with its buttons. Money is only recorded, never moved. */
export function FeedCard({
  message: m,
  onPlan,
  onPayment,
}: {
  message: FeedMessage;
  onPlan: () => void;
  onPayment: (plannedId: string | null) => void;
}) {
  const qc = useQueryClient();
  const [other, setOther] = useState(false);
  const [amount, setAmount] = useState("");
  const act = useWrite(
    (a: { action: FeedAction; plannedId?: number; amount?: number }) =>
      api.feedAction(m.id, a.action, { plannedId: a.plannedId, amount: a.amount }),
    (feed: Feed) => {
      qc.setQueryData<Feed>(["feed"], feed);
      setOther(false);
    },
  );
  const [quickError, setQuickError] = useState<Error | null>(null);
  // read / later / dismiss show their result at once; money actions wait for the server
  const quick = (action: FeedAction) => {
    setQuickError(null);
    void quickFeed(qc, [m], action).then(setQuickError);
  };
  const run = (a: { action: FeedAction; plannedId?: number; amount?: number }) =>
    QUICK_FEED_ACTIONS.includes(a.action) ? quick(a.action) : act.mutate(a);
  const words = feedWords(m);
  const plannedId = typeof m.facts.plannedId === "string" ? m.facts.plannedId : null;
  const step = typeof m.facts.step === "number" ? m.facts.step : 0;
  const open = m.status !== "acted";
  const button = (label: string, onClick: () => void, kind = "nav-text-button") => (
    <button type="button" className={kind} disabled={act.isPending} onClick={onClick}>
      {label}
    </button>
  );
  return (
    <li
      className={`nav-notification nav-feed nav-notification-${m.level}${m.status === "unread" ? " unread" : ""}`}
    >
      <div>
        <strong>{words.title}</strong>
        {!open && <span className="nav-pill">{t.done}</span>}
        {words.lines.map((line) => (
          <p key={line} className="nav-small">
            {line}
          </p>
        ))}
      </div>
      {open && (
        <div className="nav-actions">
          {m.status === "unread" && (
            <button
              type="button"
              className="nav-text-button"
              disabled={act.isPending}
              onClick={() => run({ action: "read" })}
            >
              <Check size={14} aria-hidden="true" /> {ru.notifications.markRead}
            </button>
          )}
          {m.kind === "payday_plan" && button(t.openPlan, onPlan, "nav-secondary")}
          {m.kind === "milestone" && step > 0 && plannedId && (
            <>
              {button(
                t.saved(formatMoney(step)),
                () => act.mutate({ action: "saved", plannedId: Number(plannedId), amount: step }),
                "nav-secondary",
              )}
              {button(t.otherAmount, () => setOther(!other))}
              {button(t.later, () => run({ action: "later" }))}
              {button(t.off, () => act.mutate({ action: "off", plannedId: Number(plannedId) }))}
            </>
          )}
          {m.kind === "no_income" && button(t.addIncome, () => onPayment(null), "nav-secondary")}
          {plannedId && m.kind !== "no_income" && button(t.openPayment, () => onPayment(plannedId))}
          {(m.kind === "missed" || m.kind === "no_income") &&
            button(t.dismiss, () => run({ action: "dismiss" }))}
        </div>
      )}
      {other && plannedId && (
        <form
          className="nav-form"
          onSubmit={(e) => {
            e.preventDefault();
            act.mutate({ action: "saved", plannedId: Number(plannedId), amount: Number(amount) });
          }}
        >
          <label className="nav-field">
            {t.amount}
            <MoneyInput min={1} required value={amount} onValueChange={setAmount} />
          </label>
          <button className="nav-primary" disabled={act.isPending || !Number(amount)}>
            {t.record}
          </button>
        </form>
      )}
      <FormError error={act.error ?? quickError} />
    </li>
  );
}
