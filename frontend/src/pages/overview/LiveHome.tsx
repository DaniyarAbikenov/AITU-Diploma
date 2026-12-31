import { Skel } from "@/shared/ui/Skel";
import { anchorId } from "@/shared/lib/nav-target";
import { useFeatures } from "@/shared/lib/features";
import { AssistantChat } from "@/features/assistant";
import { HomeOutlook, HomeWeek } from "@/widgets/overview";
import { forGoal, goalAccountIds } from "@/shared/lib/goal-accounts";
import { hereAddress } from "@/shared/routing/url-state";
import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { EstimateNote } from "@/shared/ui/kit";
import { bankName, ru } from "@/shared/i18n/ru";
import { formatDate, formatPercent } from "@/shared/lib/format";
import { accountNow } from "@/shared/lib/navigator-live";
import { addDays } from "@/shared/lib/safe-to-spend";
import { money, moneyIn } from "@/shared/model/model";
import { PathTodayTags } from "@/entities/path";
import { OverviewScreen, type Indicator } from "@/widgets/overview";
import { NumberRef } from "@/entities/explain";
import { KztHint, Missing } from "@/shared/ui/common";
import { LiveHero } from "@/widgets/hero";
import { liveOpRows } from "@/entities/operation";
import { IncomeSplitPanel } from "@/widgets/money-plan";
import { StaleReminder } from "@/features/stale-balance";
import { MonthStoryBanner } from "@/features/month-story";
import { PaydayCard } from "@/features/payday";
import { ReserveCard } from "@/features/reserve";
import { SpendCheck } from "@/features/spend-check";
import type { LiveProps } from "@/shared/model/types";

const t = ru.live.home;

function Accounts({ snap, obligations, goals }: LiveProps) {
  const linked = goalAccountIds(goals);
  const credits = obligations.filter(
    (o) => !o.rejected && (o.kind === "credit" || o.kind === "installment"),
  );
  return (
    <>
      {snap.usable.map((a) => (
        <div className="nav-account" key={a.id}>
          <span>
            {bankName(a.bank)} · {a.name}{" "}
            <small className="nav-small">
              ({ru.accountKind[a.kind!]}
              {forGoal(a, linked) ? `, ${ru.savings.forGoalsBadge}` : ""})
            </small>
          </span>
          <strong>
            <NumberRef id="account_balance" refId={a.id}>
              {moneyIn(accountNow(a), a.currency)}
            </NumberRef>
            <br />
            <KztHint a={a} />
          </strong>
        </div>
      ))}
      {snap.onGoalAccounts > 0 && (
        <div className="nav-account">
          <span>{ru.savings.onGoalAccounts("")}</span>
          <strong>{money(snap.onGoalAccounts)}</strong>
        </div>
      )}
      {snap.frozen > 0 && (
        <>
          <div className="nav-account">
            <span>{ru.dep.available}</span>
            <strong>{money((snap.total ?? 0) - snap.frozen)}</strong>
          </div>
          <div className="nav-account">
            <span>{ru.dep.frozen}</span>
            <strong>
              {ru.dep.frozenUntil(money(snap.frozen), formatDate(snap.unlocks[0].date, true))}
            </strong>
          </div>
        </>
      )}
      {credits.length > 0 && <p className="nav-small">{t.debtUnknown}</p>}
    </>
  );
}

export function LiveHome(props: LiveProps) {
  const { snap, go, today, goals, accounts } = props;
  const recent = useQuery(q.transactionsFor({ from: addDays(today, -60), to: today }));
  const hasOps = (recent.data?.length ?? 0) > 0;
  const resilience = useQuery({ ...q.resilience, enabled: hasOps && snap.usable.length > 0 });
  const money_ = useQuery(q.moneyPlan);
  const capital = useQuery(q.capital);
  // with property the server's figure of the accounts alone is taken: the headline never includes property
  const withAssets = capital.data && capital.data.assets > 0 ? capital.data : null;
  const short = (money_.data?.expected?.deficit ?? 0) > 0;
  const features = useFeatures();
  // the static overview: one set of blocks for everybody, nothing that comes and goes with the situation
  const fixed = features.staticOverview;
  const questsOpen = features.open("quests");
  const savingStep = useQuery({ ...q.savingsStart, enabled: features.on("savings_start") }).data
    ?.step;
  const path = useQuery({ ...q.path, enabled: questsOpen }).data,
    next = path?.stations.find((x) => x.id === path.current);
  const challenge = useQuery({ ...q.challenge, enabled: features.on("challenge") }).data?.current;
  const anyStep =
    questsOpen ||
    features.on("assistant") ||
    (features.on("savings_start") && !!savingStep) ||
    (questsOpen && features.on("challenge") && !!challenge && !challenge.finished);
  const qc = useQueryClient();
  // the overview was opened: the one daily action only the client can tell (paid once a day by the server)
  useEffect(() => {
    if (!questsOpen) return;
    api
      .pathVisit()
      .then((r) => qc.setQueryData(q.path.queryKey, r))
      .catch(() => {}); // someone who only reads is refused: the path stays as it is
  }, [qc, questsOpen]);
  const attention = snap.needsAttention.length
    ? ru.overviewCards.waiting(snap.needsAttention.map((a) => bankName(a.bank)).join(", "))
    : null;
  const plan = money_.data?.plan;
  const indicators: Indicator[] = [
    {
      key: "score",
      label: t.scoreTitle,
      value: resilience.data ? `${resilience.data.score} / 100` : undefined,
      hint: resilience.data
        ? resilience.data.pShortfall == null
          ? t.scoreNoChance(resilience.data.historyDays ?? 0, resilience.data.needDays ?? 90)
          : t.scoreShortfall(
              formatPercent(resilience.data.pShortfall),
              resilience.data.pShortfallPlan == null
                ? null
                : formatPercent(resilience.data.pShortfallPlan),
            )
        : resilience.isFetching
          ? ru.common.loading
          : t.scoreEmpty,
      action:
        resilience.data && features.open("forecast")
          ? {
              label: ru.overviewCards.scoreParts,
              onClick: () => go("forecast", { focus: "forecast-summary" }),
            }
          : undefined,
    },
    {
      key: "reserve",
      label: t.reserveTitle,
      // the card's place is held while the plan is counted: the column next to the answer must not grow later
      card: !money_.data ? (
        <div className="nv-card-hold" aria-busy="true">
          <Skel h={22} w="50%" />
          <Skel h={16} w="85%" />
          <Skel h={56} r={12} />
        </div>
      ) : (
        <ReserveCard
          reserve={money_.data.accounts.reserve}
          days={
            <NumberRef id="reserve_days">
              {t.reserveDays(money_.data.accounts.reserve.days ?? 0)}
            </NumberRef>
          }
          missing={
            money_.data.accounts.reserve.savings === null ? t.reserveNoSavings : t.reserveNoExpenses
          }
          note={
            snap.reserveDaysWithEarly !== null &&
            ru.dep.early(t.reserveDays(snap.reserveDaysWithEarly))
          }
        />
      ),
    },
    {
      key: "accounts",
      label: t.capitalTitle,
      // money on the accounts only: property lives in the profile and in «Мой путь»
      value:
        withAssets?.accounts != null
          ? money(withAssets.accounts)
          : snap.usable.length
            ? money(snap.total ?? 0)
            : undefined,
      hint: (
        <>
          {!snap.usable.length && (
            <Missing
              action={t.noAccountsAction}
              onAction={() => go("profile", { section: "finance", focus: "accounts" })}
            >
              {t.noAccounts}
            </Missing>
          )}
          {attention && <p>{attention}</p>}
        </>
      ),
      details: snap.usable.length
        ? { summary: ru.overviewCards.byAccounts, content: <Accounts {...props} /> }
        : undefined,
    },
  ];
  return (
    <OverviewScreen
      hero={<LiveHero {...props} fixed={fixed} />}
      before={
        <>
          {!fixed && (
            <StaleReminder
              accounts={accounts}
              today={today}
              userId={props.me.id}
              notify={props.notify}
            />
          )}
          <PaydayCard notify={props.notify} />
          {/* split proposals only once a statement is imported: before that the money may already be gone */}
          {!fixed && accounts.some((a) => a.balanceSource === "statement") && (
            <IncomeSplitPanel notify={props.notify} />
          )}
        </>
      }
      outlook={
        snap.usable.length > 0 ? (
          <HomeOutlook
            go={go}
            chanceWaiting={recent.isPending || (hasOps && resilience.isPending)}
            odds={resilience.data}
          />
        ) : undefined
      }
      aside={snap.usable.length > 0 ? <SpendCheck /> : undefined}
      attention={features.on("month_story") && !fixed && <MonthStoryBanner go={go} />}
      goals={
        features.open("goals")
          ? {
              rows: goals.slice(0, 3).map((g) => ({
                ...g,
                savedNode: (
                  <NumberRef id="goal_saved" refId={g.id}>
                    {money(g.saved)}
                  </NumberRef>
                ),
              })),
              empty: (
                <Missing action={ru.plan.createGoal} onAction={() => go("goals")}>
                  {ru.overviewCards.noGoals}
                </Missing>
              ),
              onAll: () => go("goals"),
            }
          : undefined
      }
      step={
        anyStep && (
          <section className="nv-block nv-step" id={anchorId("home-next")}>
            <div>
              {features.open("quests") && (
                <>
                  <h2>{next ? ru.rest.path.nextStep : ru.rest.path.myPath}</h2>
                  <p>
                    {!path ? (
                      <Skel h={20} w="70%" />
                    ) : next ? (
                      `${next.label} · +${next.xp} XP`
                    ) : (
                      ru.rest.path.allPassed(path.level)
                    )}
                  </p>
                  {path && <PathTodayTags today={path.today} xp={path.todayXp} />}
                </>
              )}
              {features.on("savings_start") && savingStep && (
                <button type="button" className="nv-link" onClick={() => go("savings")}>
                  {ru.savingsStart.pathLine(savingStep.xp)}
                </button>
              )}
              {questsOpen && features.on("challenge") && challenge && !challenge.finished && (
                <button
                  type="button"
                  className="nv-link"
                  onClick={() => go("quests", { focus: "challenge" })}
                >
                  {challenge.name}:{" "}
                  {ru.live.challenge.spent(money(challenge.spent), money(challenge.limit))}
                </button>
              )}
            </div>
            {features.open("quests") && (
              <button className="nav-secondary" onClick={() => go("quests")}>
                {ru.rest.path.openMyPath}
              </button>
            )}
            {features.on("assistant") && <AssistantChat />}
          </section>
        )
      }
      indicators={indicators}
      glance={
        <>
          {!money_.data && (
            <section className="nv-block nv-week nv-card-hold" aria-busy="true">
              <Skel h={22} w="55%" />
              <Skel h={150} r={12} />
            </section>
          )}
          {money_.data?.week && (
            <HomeWeek
              week={money_.data.week}
              limit={money_.data.plan?.limitDaily ?? null}
              asOf={money_.data.asOf}
            />
          )}
        </>
      }
      indicatorsNote={resilience.data && <EstimateNote asOf={resilience.data.as_of} />}
      recent={
        features.open("transactions")
          ? {
              rows: recent.isPending
                ? undefined
                : liveOpRows((recent.data ?? []).slice(0, 4), accounts),
              empty: (
                <Missing
                  action={t.importAction}
                  onAction={() =>
                    go("transactions", {
                      import: "1",
                      focus: "import",
                      back: hereAddress("home-operations"),
                    })
                  }
                >
                  {t.noOperations}
                </Missing>
              ),
              onAll: () => go("transactions"),
            }
          : undefined
      }
    />
  );
}
