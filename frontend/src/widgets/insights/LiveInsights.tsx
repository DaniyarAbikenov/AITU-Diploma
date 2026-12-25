import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, X } from "lucide-react";
import { api, q } from "@/shared/api/client";
import type { SmartCard } from "@/shared/api/types";
import { EstimateNote } from "@/shared/ui/kit";
import { ru } from "@/shared/i18n/ru";
import type { Go, Tab } from "@/shared/model/model";
import { money } from "@/shared/model/model";
import { Panel } from "@/shared/ui/shared";
import { hereAddress, parseTarget } from "@/shared/routing/url-state";
import { cardTab } from "@/shared/routing/card-tab";
import { Missing } from "@/shared/ui/common";
import { useWrite } from "@/shared/ui/hooks";
import { PeriodInput } from "@/shared/ui/PeriodInput";
import { shiftDay } from "@/shared/lib/date-input";
import { presetPeriod, samePeriod, type Period } from "@/shared/lib/period";
import { todayIn } from "@/shared/lib/safe-to-spend";

const t = ru.insights;
/** Insight links from the server still use the old page paths: map them to Navigator tabs. */
const TAB: Record<string, Tab> = {
  "/expenses": "transactions",
  "/debts": "payments",
  "/forecast": "forecast",
  "/resilience": "forecast",
  "/scenarios": "forecast",
  "/macro": "forecast",
  "/goals": "goals",
  "/settings": "profile",
};

/** "of which loans and instalments" under a month's spending: early repayments make the month look larger. */
function CreditPart({ value }: { value?: number }) {
  if (!value) return null;
  return (
    <span className="nav-small nv-own-line">
      {t.ofWhichCredit} {money(value)}
    </span>
  );
}

export function MonthEndPanel() {
  const today = todayIn();
  const [period, setPeriod] = useState<Period>(() => presetPeriod("thisMonth", today));
  const isMonth = samePeriod(period, presetPeriod("thisMonth", today));
  const me = useQuery(isMonth ? q.monthEnd : q.monthEndRange(period.from, period.to));
  const f = me.data;
  return (
    <Panel title={isMonth ? t.monthTitle : t.periodTitle}>
      <PeriodInput
        value={period}
        onChange={setPeriod}
        max={shiftDay(today, 180)}
        maxDays={366}
        today={today}
      />
      {me.isPending ? (
        <p className="nav-small">{ru.common.loading}</p>
      ) : me.isError || !f ? (
        <Missing>{t.monthEmpty}</Missing>
      ) : (
        <>
          <p className="nav-large">
            {f.basis === "stated" || f.low === f.high
              ? t.monthStated(money(f.median))
              : t.monthLine(money(f.median))}
          </p>
          {f.basis !== "stated" && f.low !== f.high && (
            <p className="nav-small">
              {money(f.low)} – {money(f.high)}
            </p>
          )}
          <div className="nav-formula">
            <div>
              <span>
                {isMonth ? t.spent : t.spentPeriod}
                <CreditPart value={f.creditSoFar} />
              </span>
              <strong>{money(f.spentSoFar)}</strong>
            </div>
            <div>
              <span>
                {isMonth ? t.prev : t.prevPeriod}
                <CreditPart value={f.prevCredit} />
              </span>
              <strong>{money(f.prevMonth)}</strong>
            </div>
          </div>
          <div className="nav-actions">
            {f.drivers.length > 0 && <span className="nav-small">{t.versus}</span>}
            {f.drivers.map((d) => (
              <span key={d.label} className="nav-pill">
                {d.label} {d.delta > 0 ? "+" : ""}
                {money(d.delta)}
              </span>
            ))}
          </div>
          <EstimateNote asOf={f.as_of} />
        </>
      )}
    </Panel>
  );
}

/** «Главное сейчас»: smart cards from the knowledge base first, then the older forecast-based insights,
 * at most three cards together (the dashboard limit of the knowledge base). */
export function InsightsPanel({ go, compact }: { go: Go; compact?: boolean }) {
  const smart = useQuery(q.smartInsights("dashboard"));
  const ins = useQuery(q.insights);
  const dismiss = useWrite(
    (id: string) => api.dismissInsight(id),
    () => undefined,
  );
  const cards = smart.data ?? [];
  const legacy = (ins.data ?? []).slice(0, Math.max(0, 3 - cards.length));
  return (
    <Panel title={t.title}>
      {smart.isPending && ins.isPending ? (
        <p className="nav-small">{ru.common.loading}</p>
      ) : !cards.length && !legacy.length ? (
        <p className="nav-small">{t.empty}</p>
      ) : (
        <div className="nav-live-list">
          {cards.map((c) => (
            <SmartCardView key={c.key} card={c} go={go} compact={compact} />
          ))}
          {legacy.map((i) => (
            <div className="nav-live-row" key={i.id}>
              <div>
                <span
                  className={`nav-pill ${i.status === "ok" ? "ok" : i.status === "warn" ? "warn" : "off"}`}
                >
                  {ru.debts.dtiStatus[i.status]}
                </span>{" "}
                <strong>{i.title}</strong>
                <p className="nav-small">{i.why}</p>
                <button className="nav-text-button" onClick={() => go(TAB[i.to] ?? "home")}>
                  {i.action} <ArrowRight size={14} />
                </button>
              </div>
              <button
                className="nav-text-button"
                aria-label={t.hide}
                disabled={dismiss.isPending}
                onClick={() => dismiss.mutate(i.id)}
              >
                <X size={16} />
              </button>
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}

/** One smart card: fact, one action that opens a view, hide / remind later, and «why I see this». */
export function SmartCardView({
  card,
  go,
  compact,
}: {
  /** only the title and the actions; the sentence moves under «Как это посчитано» */ compact?: boolean;
  card: SmartCard;
  go: (t: Tab, extra?: Record<string, string | null>) => void;
}) {
  const s = ru.smart;
  const hide = useWrite(
    (key: string) => api.hideSmart(key),
    () => undefined,
  );
  const later = useWrite(
    (key: string) => api.snoozeSmart(key, 3),
    () => undefined,
  );
  const putOff = (
    <>
      <button
        className="nav-text-button"
        disabled={later.isPending}
        onClick={() => later.mutate(card.key)}
      >
        {s.later}
      </button>
      <button
        className="nav-text-button"
        disabled={hide.isPending}
        onClick={() => hide.mutate(card.key)}
      >
        {s.hide}
      </button>
    </>
  );
  return (
    <article className="nav-live-row" aria-label={card.title}>
      <div>
        {card.critical && <span className="nav-pill off">{s.critical}</span>}{" "}
        <strong>{card.title}</strong>
        {!compact && <p className="nav-small">{card.text}</p>}
        <div className="nav-actions">
          <button
            className="nav-secondary"
            onClick={() => {
              // «transactions?kind=transfers&month=all»: the view and the filters that are set when it opens
              // «profile?section=finance#accounts»: the block of that view (?focus=); a card that opens the import
              // gets this screen as the way back
              const { tab, extra } = parseTarget(card.tab);
              go(cardTab(tab), extra.import === "1" ? { ...extra, back: hereAddress() } : extra);
            }}
          >
            {card.actionLabel}
          </button>
          {!compact && putOff}
        </div>
        {(compact || !!card.why.how?.length) && (
          <details className="nav-small">
            <summary>{compact ? s.more : ru.notifications.how}</summary>
            {compact && <p>{card.text}</p>}
            {card.why.how?.map((line) => (
              <p key={line}>{line}</p>
            ))}
            {compact && <div className="nav-actions">{putOff}</div>}
          </details>
        )}
      </div>
    </article>
  );
}
