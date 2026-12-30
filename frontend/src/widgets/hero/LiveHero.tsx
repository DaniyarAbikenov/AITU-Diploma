import { Skel } from "@/shared/ui/Skel";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { formatDayShort } from "@/shared/lib/format";
import { formatDay } from "@/shared/lib/navigator-live";
import { dayCount, money, type Tab } from "@/shared/model/model";
import { parseTarget } from "@/shared/routing/url-state";
import { PayHero } from "@/entities/plan";
import { liveStops } from "@/entities/plan";
import { FactChip, FactSheet } from "@/shared/ui/FactChip";
import {
  AccountsFact,
  ChanceFact,
  LateFact,
  FreeFact,
  IncomeFact,
  NeedsFact,
  PaymentsFact,
  ProtectedFact,
} from "./HeroFacts";
import { chancePercent, lateLimit } from "@/shared/lib/limit-chance";
import { ConfirmIncomeDialog, ReceiveIncomeDialog } from "@/features/income";
import { DelayButton, LateAnswers, type Payout } from "@/features/income";
import { incomeStatus } from "@/entities/income";
import { PaydayPlanButton } from "@/features/payday";
import { Missing } from "@/shared/ui/common";
import { FormError } from "@/features/forms";
import { useWrite } from "@/shared/ui/hooks";
import { NumberRef } from "@/entities/explain";
import { SpendStrategy } from "@/features/strategy";
import { useFeature } from "@/shared/lib/features";
import { forgetNotes, hideNote, HIDEABLE_NOTES, noteHidden } from "@/shared/lib/hero-note";
import type { LiveProps } from "@/shared/model/types";

const t = ru.plan,
  f = ru.plan.hero,
  h = ru.live.home;

/** The spending limit of the working mode. The figures are computed by the server only. */
export function LiveHero({ fixed = false, ...props }: LiveProps & { fixed?: boolean }) {
  const { snap, go } = props;
  const strategy = useFeature("spend_strategy"),
    savings = useFeature("savings_start");
  const { data, isPending, error } = useQuery(q.moneyPlan);
  const [confirming, setConfirming] = useState(false);
  const [arrived, setArrived] = useState<Payout | null>(null); // the late payout the user says has come
  const [morePayments, setMorePayments] = useState(false);
  const [, setHidden] = useState(0); // redraws after a note is hidden
  const windfall = useWrite(
    (v: { id: string; include: boolean }) => api.setWindfall(v.id, v.include),
    () => props.notify(ru.crud.saved),
  );
  const p = data?.plan;
  const title = t.title;
  const planTag = p ? (p.message?.tag ?? null) : undefined;
  useEffect(() => {
    if (planTag !== undefined) forgetNotes(planTag);
  }, [planTag]);
  if (!data || !p)
    return (
      <PayHero
        title={title}
        state={
          isPending ? (
            <div
              className="nv-skel-stack"
              aria-busy="true"
              role="status"
              aria-label={ru.common.loading}
              // the answer is tall (the figures, the facts, what is ahead): a short stand-in would push the blocks
              // under it down by a screen when it arrives
              style={{ minHeight: 520, alignContent: "start" }}
            >
              <Skel h={48} w="60%" />
              <Skel h={20} w="40%" />
              <Skel h={44} />
            </div>
          ) : error ? (
            <p className="nav-error" role="alert">
              {error.message}
            </p>
          ) : (
            <Missing
              action={h.noAccountsAction}
              onAction={() => go("profile", { section: "finance", focus: "accounts" })}
            >
              {h.noAccounts}
            </Missing>
          )
        }
      />
    );
  const status = incomeStatus(data, p, props.incomes);
  // said by the line below: each expected payout is its own point there
  const repeated = new Set([
    h.expected.uncounted,
    ...(data.expected?.items ?? []).map((x) =>
      x.type === "due" ? "" : h.expected.item(x.name, money(x.amount), formatDay(x.date)),
    ),
  ]);
  const openPayments = (close: () => void) => () => {
    close();
    go("payments", { focus: "obligations" });
  };
  // the static overview keeps one form for everybody; what the server says about a shortage is still told below
  const mode = fixed ? "normal" : p.mode;
  const short = mode !== "normal";
  const survival = mode === "survival";
  const lasts = p.runwayDays ?? 0;
  const chance = fixed ? null : chancePercent(p.odds, mode, p.horizon);
  const lateSum = fixed ? null : lateLimit(p.odds, p.limitDaily, mode, p.horizon);
  // one message at a time: when the expected money covers the shortage, that is said instead of the plain words of the
  // mode; the server's message already names the shortage, so the red line stays only for what it does not know
  const covered = p.deficit > 0 && !status.alert;
  // the expected payout covers the shortage: no plain words about it and no advice to spend less
  const message =
    (covered && (!p.message?.tag || p.message.tag === "trim")) || noteHidden(p.message?.tag)
      ? null
      : p.message;
  const alert = message && !data.expected?.items.length ? undefined : status.alert;
  const late = message?.tag === "income_late" ? p.late?.[0] : undefined;
  const due = data.expected?.items.find((x) => x.type === "due");
  const button = status.action && (
    <button
      type="button"
      className="nav-primary"
      onClick={() => (status.action === "dates" ? go("dates") : setConfirming(true))}
    >
      {
        {
          receive: h.late.arrived,
          confirm: h.expected.confirm,
          add: h.expected.add,
          dates: h.expected.openDates,
        }[status.action]
      }
    </button>
  );
  const hero = (
    <PayHero
      title={survival ? f.survivalTitle : title}
      amount={survival ? dayCount(lasts) : money(p.limitDaily)}
      unit={survival ? (lasts ? f.lasts : f.lastsToday) : short ? f.onlyNeeds : f.perDayUnit}
      period={
        <>
          <span>
            {survival ? f.lastsHow : f.untilMonthEnd(formatDayShort(p.until), dayCount(p.days))}
          </span>
          {chance !== null && (
            <>
              {" · "}
              <FactChip
                className="nv-hero-chance"
                title={f.chanceTitle}
                sheet={() => <ChanceFact limit={p.limitDaily} />}
              >
                {f.chanceLine(`${chance}%`)}
              </FactChip>
            </>
          )}
          {lateSum !== null && (
            <>
              {" · "}
              <FactChip
                className="nv-hero-chance"
                title={f.lateTitle}
                sheet={() => <LateFact sum={lateSum} />}
              >
                {f.lateLine(money(lateSum))}
              </FactChip>
            </>
          )}
        </>
      }
      tiles={
        (p.needsDaily > 0 || short) && (
          <>
            {mode === "needs" ? (
              <FactChip
                className="nv-tile"
                title={f.paymentsTitle(formatDay(p.until))}
                sheet={(close) => <PaymentsFact props={props} p={p} onOpen={openPayments(close)} />}
              >
                <span>{f.coverTile}</span>
                <strong>{money(p.paymentsCover)}</strong>
              </FactChip>
            ) : (
              <FactChip
                className="nv-tile"
                title={f.needsTitle}
                sheet={(close) => (
                  <NeedsFact
                    data={data}
                    p={p}
                    onOpen={() => {
                      close();
                      go("payments", { focus: "needs" });
                    }}
                  />
                )}
              >
                <span>{survival ? f.stretch(formatDay(p.until)) : f.needsTile}</span>
                <strong>{money(p.limitDaily - p.freeDaily)}</strong>
              </FactChip>
            )}
            {short ? (
              <FactChip
                className="nv-tile"
                title={f.paymentsTitle(formatDay(p.until))}
                sheet={(close) => <PaymentsFact props={props} p={p} onOpen={openPayments(close)} />}
              >
                <span>{survival ? f.shortAllTile : f.shortTile}</span>
                <strong>{money(p.deficit)}</strong>
              </FactChip>
            ) : (
              <FactChip
                className="nv-tile"
                title={f.freeTitle}
                sheet={() => <FreeFact data={data} p={p} />}
              >
                <span>{f.freeTile}</span>
                <strong>{money(p.freeDaily)}</strong>
              </FactChip>
            )}
          </>
        )
      }
      formula={
        <>
          <FactChip
            title={f.accountsTitle}
            sheet={(close) => (
              <AccountsFact
                data={data}
                onOpen={() => {
                  close();
                  go("profile", { section: "finance", focus: "accounts" });
                }}
                onSplit={
                  p.windfall?.include
                    ? () => {
                        close();
                        windfall.mutate({ id: p.windfall!.id, include: false });
                      }
                    : undefined
                }
              />
            )}
          >
            {f.chipAccounts(money(data.liquid ?? 0))}
          </FactChip>
          <span aria-hidden="true">−</span>
          <FactChip
            title={f.paymentsTitle(formatDay(p.until))}
            sheet={(close) => <PaymentsFact props={props} p={p} onOpen={openPayments(close)} />}
          >
            {f.chipPayments(money(p.committed))}
          </FactChip>
          {p.incoming.length > 0 && (
            <>
              <span aria-hidden="true">+</span>
              <FactChip title={f.incomeTitle} sheet={() => <IncomeFact p={p} />}>
                {f.chipIncome(money(p.incoming.reduce((sum, x) => sum + x.amount, 0)))}
              </FactChip>
            </>
          )}
          {data.protected > 0 && (
            <>
              <span aria-hidden="true">−</span>
              <FactChip title={f.protectedTitle} sheet={() => <ProtectedFact data={data} />}>
                {f.chipProtected(money(data.protected))}
              </FactChip>
            </>
          )}
        </>
      }
      split={
        !short && p.needsDaily > 0 && p.freeDaily > 0
          ? { need: p.limitDaily - p.freeDaily, free: p.freeDaily }
          : undefined
      }
      alert={alert}
      message={
        message && (
          <>
            <strong>{message.title}</strong>
            <p>{message.text}</p>
            {late && (
              <LateAnswers
                key={late.id}
                item={late}
                asOf={data.asOf}
                onArrived={() => setArrived(late)}
                notify={props.notify}
              />
            )}
            {!button && !late && (
              <button
                type="button"
                className="nav-text-button"
                onClick={() => {
                  const { tab, extra } = parseTarget(message.action.target);
                  go(tab as Tab, extra);
                }}
              >
                {message.action.label}
              </button>
            )}
            {message.tag && (HIDEABLE_NOTES as readonly string[]).includes(message.tag) && (
              <button
                type="button"
                className="nav-text-button"
                onClick={() => {
                  hideNote(message.tag!);
                  setHidden((n) => n + 1);
                }}
              >
                {f.hideNote}
              </button>
            )}
            {message.tag === "windfall" && p.windfall && (
              <button
                type="button"
                className="nav-text-button"
                disabled={windfall.isPending}
                onClick={() =>
                  windfall.mutate({ id: p.windfall!.id, include: !p.windfall!.include })
                }
              >
                {p.windfall.include ? f.windfallPart : f.windfallAll}
              </button>
            )}
            <FormError error={windfall.error} />
            {message.disclaimer && <small className="nav-small">{message.disclaimer}</small>}
          </>
        )
      }
      notice={
        (status.notice || button) && (
          <>
            {status.notice && (
              <>
                <strong>{status.notice.title}</strong>
                {status.notice.lines
                  .filter((line) => !repeated.has(line))
                  .map((line) => (
                    <p key={line}>{line}</p>
                  ))}
              </>
            )}
            <div className="nav-actions">
              {button}
              {due && (
                <DelayButton key={due.id} item={due} asOf={data.asOf} notify={props.notify} />
              )}
            </div>
          </>
        )
      }
      note={
        <>
          <PaydayPlanButton notify={props.notify} />
          {savings && (
            <button type="button" className="nav-text-button" onClick={() => go("savings")}>
              {ru.savingsStart.where_cut}
            </button>
          )}
          {(p.needsSource === "history" || p.needsSource === "minimum") && (
            <Missing action={t.addNeeds} onAction={() => go("payments", { focus: "needs" })}>
              {t.needsMissing[p.needsSource]}
            </Missing>
          )}
          {snap.confirmedPayments.length === 0 && (
            <Missing
              action="Открыть платежи и доходы"
              onAction={() => go("payments", { focus: "obligations" })}
            >
              {h.noPayments}
            </Missing>
          )}
        </>
      }
      stops={liveStops(props, data, p)}
      onMore={() => setMorePayments(true)}
      summary={<NumberRef id="safe_daily">{ru.explain.where}</NumberRef>}
    />
  );
  return (
    <>
      {hero}
      <FactSheet
        open={morePayments}
        onOpenChange={setMorePayments}
        title={f.paymentsTitle(formatDay(p.until))}
      >
        <PaymentsFact props={props} p={p} onOpen={openPayments(() => setMorePayments(false))} />
      </FactSheet>
      {strategy && <SpendStrategy data={data} go={go} notify={props.notify} />}
      {(arrived || (confirming && status.action === "receive")) && (
        <ReceiveIncomeDialog
          items={
            arrived
              ? [{ ...arrived, type: "due" }]
              : data.expected!.items.filter((x) => x.type === "due")
          }
          accounts={snap.usable.filter(
            (a) => a.currency === "KZT" && (a.kind === "current" || a.kind === "cash"),
          )}
          asOf={data.asOf}
          onClose={() => {
            setConfirming(false);
            setArrived(null);
          }}
          notify={props.notify}
        />
      )}
      {confirming && status.action !== "receive" && (
        <ConfirmIncomeDialog
          incomes={props.incomes}
          asOf={data.asOf}
          onClose={() => setConfirming(false)}
          notify={props.notify}
        />
      )}
    </>
  );
}
