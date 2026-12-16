import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { ru } from "@/i18n/ru";
import { formatDate } from "@/lib/format";
import { formatDay } from "@/lib/navigator-live";
import { dayCount, money } from "../model";
import { PayHero } from "../screens/PayHero";
import { liveStops, minus } from "./live-stops";
import { ConfirmIncomeDialog, ReceiveIncomeDialog } from "./ConfirmIncome";
import { incomeStatus } from "./income-status";
import { Missing } from "./common";
import { useFreshness } from "./freshness";
import { NumberRef } from "../explain/NumberRef";
import { SpendStrategy } from "./SpendStrategy";
import { SPEND_STRATEGY_ENABLED } from "@/lib/spend-strategy";
import type { LiveProps } from "./types";

const t = ru.plan,
  h = ru.live.home;

/** The spending limit of the working mode. The figures are computed by the server only. */
export function LiveHero(props: LiveProps) {
  const { snap, go } = props;
  const { stale } = useFreshness();
  const { data, isPending, error } = useQuery(q.moneyPlan);
  const [confirming, setConfirming] = useState(false);
  const p = data?.plan;
  const hasNeeds = !!data?.needs.length;
  const title = hasNeeds ? t.title : t.titleNoNeeds;
  if (!data || !p)
    return (
      <PayHero
        title={title}
        state={
          isPending ? (
            <p>{ru.common.loading}</p>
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
  const rows: [string, string][] = [["Текущие счета и наличные", money(data.liquid ?? 0)]];
  if (data.protected > 0) rows.push([t.protected, minus(data.protected)]);
  rows.push(["Подтверждённые платежи в горизонте", minus(p.committed)]);
  if (hasNeeds) rows.push([t.needs(formatDay(p.until)), minus(p.needs)]);
  rows.push(["Дней в горизонте", ru.common.days(p.days)]);
  const status = incomeStatus(data, p, props.incomes);
  const button = status.action && (
    <button
      type="button"
      className="nav-primary"
      onClick={() => (status.action === "dates" ? go("dates") : setConfirming(true))}
    >
      {
        {
          receive: h.expected.confirm,
          confirm: h.expected.confirm,
          add: h.expected.add,
          dates: h.expected.openDates,
        }[status.action]
      }
    </button>
  );
  const hero = (
    <PayHero
      title={title}
      amount={<NumberRef id="safe_daily">{money(p.safeDaily)}</NumberRef>}
      period={
        <>
          <span>до {formatDay(p.until)} включительно</span> <span>· {dayCount(p.days)}</span>
        </>
      }
      alert={status.alert}
      notice={
        (status.notice || button) && (
          <>
            {status.notice && (
              <>
                <strong>{status.notice.title}</strong>
                {status.notice.lines.map((line) => (
                  <p key={line}>{line}</p>
                ))}
              </>
            )}
            {button}
          </>
        )
      }
      note={
        <>
          {!data.everydayKnown && (
            <Missing action={t.addNeeds} onAction={() => go("payments", { focus: "needs" })}>
              {t.needsMissing}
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
      summary={
        <>
          {money(data.liquid ?? 0)} на счетах
          {data.protected > 0 && <> − {money(data.protected)} отложено</>} − {money(p.committed)}{" "}
          платежей
          {hasNeeds && <> − {money(p.needs)} на нужды</>}, срок {dayCount(p.days)}
        </>
      }
      calculation={{
        title: h.howTitle,
        description: stale
          ? `Предварительный расчёт на ${formatDate(data.asOf, true)}`
          : `Расчёт на ${formatDate(data.asOf, true)}`,
        rows: [...rows, ["Можно тратить в день", money(p.safeDaily)]],
        notes: [
          h.formula,
          p.horizon === "income" ? h.safeIncome : h.safeMonthEnd,
          ...(data.liquidForeign > 0 ? [t.foreign(money(data.liquidForeign))] : []),
        ],
      }}
    />
  );
  return (
    <>
      {hero}
      {SPEND_STRATEGY_ENABLED && <SpendStrategy data={data} go={go} notify={props.notify} />}
      {confirming && status.action === "receive" && (
        <ReceiveIncomeDialog
          items={data.expected!.items.filter((x) => x.type === "due")}
          accounts={snap.usable.filter(
            (a) => a.currency === "KZT" && (a.kind === "current" || a.kind === "cash"),
          )}
          asOf={data.asOf}
          onClose={() => setConfirming(false)}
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
