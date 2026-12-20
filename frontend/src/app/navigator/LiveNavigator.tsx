import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Check, LogIn, Plus, Upload } from "lucide-react";
import { API_MODE, q } from "@/shared/api/client";
import { Loading } from "@/shared/ui/kit";
import { ru } from "@/shared/i18n/ru";
import { demoEnabled } from "@/shared/lib/env";
import { trackScreen } from "@/shared/lib/analytics";
import { liveSnapshot } from "@/shared/lib/navigator-live";
import { setProfileZone, todayIn } from "@/shared/lib/safe-to-spend";
import { useSession } from "@/shared/lib/auth";
import { useFeatures } from "@/shared/lib/features";
import { clearSharedFile, hasSharedFile, takeSharedFile } from "@/shared/lib/shared-file";
import { dataFreshness, type Freshness } from "@/shared/lib/data-freshness";
import { FreshnessBadge } from "@/shared/ui/common";
import { FreshnessContext } from "@/shared/ui/freshness";
import { NavigatorFrame, type NavMode } from "@/widgets/shell/NavigatorFrame";
import { MoreScreen } from "@/pages/more/MoreScreen";
import type { PlusActions } from "@/widgets/shell/PlusMenu";
import { type Tab } from "@/shared/model/model";
import {
  hereAddress,
  replaceTab,
  tabFromUrl,
  useOnceParam,
  useUrlTab,
} from "@/shared/routing/url-state";
import { FaqTab } from "@/pages/faq/FaqTab";
import { ExplainContext } from "@/entities/explain/context";
import { ExplainView } from "@/widgets/explain/ExplainView";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/shared/ui/dialog";
import { DayOutlet } from "@/entities/day/DayDialog";
import { Panel } from "@/shared/ui/shared";
import { LiveDates } from "@/pages/plan/LiveDates";
import { LivePlanPayments } from "@/widgets/payments/LivePlanPayments";
import { LiveForecast } from "@/pages/plan/LiveForecast";
import { LiveDay } from "@/pages/plan/LiveDay";
import { LiveGoals } from "@/pages/goals/LiveGoals";
import { LiveSavingsStart } from "@/pages/savings/LiveSavingsStart";
import { LivePath } from "@/pages/path/LivePath";
import { usePathSync } from "@/features/path-sync/usePathSync";
import { ReactionLayer } from "@/widgets/reaction/ReactionLayer";
import { readAnimations } from "@/shared/lib/navigator-effects";
import { LiveHome } from "@/pages/overview/LiveHome";
import { LivePlanMonth } from "@/pages/plan/LivePlan";
import { LiveProfile } from "@/widgets/profile/LiveProfile";
import { LiveTransactions } from "@/pages/operations/LiveTransactions";
import { NotificationBell } from "@/widgets/notifications/NotificationBell";
import { TxDialog } from "@/features/forms/forms";
import { Tour } from "@/features/tour/Tour";
import { useInstallNudgeAllowed } from "@/features/install/InstallPrompt";
import { useTour } from "@/features/tour/useTour";
import type { LiveGoal, LiveProps } from "@/shared/model/types";

/** Working mode: the signed-in user's data from /api/v1, "today" in the user's time zone (BR-06). */
export function LiveNavigator({
  onMode,
  signedIn,
}: {
  onMode: (m: NavMode) => void;
  signedIn: boolean;
}) {
  const [tab, setTab] = useUrlTab(),
    [toast, setToast] = useState(""),
    [explained, setExplained] = useState<{ id: string; ref: string | null } | null>(null);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 4500);
    return () => clearTimeout(timer);
  }, [toast]);
  useEffect(() => {
    if (signedIn) trackScreen(tab); // `tab` is one of the fixed ids of model.ts
  }, [signedIn, tab]);
  const features = useFeatures();
  const closed = signedIn && features.ready && !features.open(tab);
  const landing = features.first;
  useEffect(() => {
    if (closed) replaceTab(landing); // an old link or a section closed while it was open
  }, [closed, landing]);
  const go = (t: Tab, extra?: Record<string, string | null>) => {
    if (!features.open(t)) return setToast(ru.site.sectionClosed);
    setTab(t, extra);
    // a view with a block to land on (?focus=) is scrolled to that block, not to the top
    if (!extra?.focus) window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const on = { enabled: signedIn, retry: false } as const;
  const meQ = useQuery({ ...q.me, ...on }),
    accQ = useQuery({ ...q.accounts, ...on }),
    obQ = useQuery({ ...q.obligations, ...on }),
    incQ = useQuery({ ...q.income, ...on }),
    goalQ = useQuery({ ...q.goals, ...on }),
    planQ = useQuery({ ...q.planned, ...on });
  const results = [meQ, accQ, obQ, incQ, goalQ, planQ];
  const moneyQ = useQuery({ ...q.moneyPlan, ...on });
  const tour = useTour(meQ.data, !results.some((r) => r.isPending || r.isError));
  // stations are checked on entering and on every change of view; a shortage gets no celebration
  const sync = usePathSync({
    enabled: signedIn && meQ.isSuccess,
    tab,
    // no celebration over the tour either
    quiet: (moneyQ.data?.expected?.deficit ?? 0) > 0 || tour.open || meQ.data?.tourDone === false,
    notify: setToast,
  });
  // ?add=1 (shortcut «Добавить операцию» of the installed app) opens the new operation once the data is here
  const addAsked = useOnceParam("add") === "1";
  const [txOpen, setTxOpen] = useState(addAsked);
  // «Импорт выписки» next to «Добавить операцию»: on the operations screen it opens the window there, from any other
  // screen it opens the operations with the import and returns where it was started (?back=)
  const [importAsk, setImportAsk] = useState(0);
  const startImport = () => {
    if (tab === "transactions") setImportAsk((n) => n + 1);
    else go("transactions", { import: "1", back: hereAddress() });
  };
  // a PDF sent from another app (manifest share_target): taken once the user's data is here, then the import
  // opens with it; an observer and an administrator in someone else's account never see it
  const session = useSession();
  const [shared, setShared] = useState<File | null>(null),
    [shareWaits, setShareWaits] = useState(false);
  const canImport =
    !session?.back &&
    session?.user.role !== "observer" &&
    features.on("imports") &&
    features.open("transactions");
  const tourPending = tour.open || meQ.data?.tourDone === false;
  useEffect(() => {
    if (!signedIn) {
      void hasSharedFile().then(setShareWaits);
      return;
    }
    if (!meQ.isSuccess || session === undefined) return; // who it is (observer, impersonation) is not known yet
    if (!canImport) {
      void clearSharedFile();
      return;
    }
    // the first tour moves between views: the file waits until it is over
    if (tourPending) return;
    // no cancel flag: the record is already removed when it is read, the file must not be lost
    void takeSharedFile().then((file) => {
      if (!file) return;
      setShared(file);
      if (tabFromUrl() !== "transactions") setTab("transactions");
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per sign-in
  }, [signedIn, meQ.isSuccess, session === undefined, canImport, tourPending]);
  // the install notice appears by itself only here: signed in, the data loaded, no tour, the person's own account
  useInstallNudgeAllowed(
    signedIn &&
      meQ.isSuccess &&
      session !== undefined &&
      !tour.open &&
      meQ.data?.tourDone !== false &&
      !session?.back &&
      !meQ.data?.mustChangePassword,
  );
  const fresh: { value?: Freshness } = {};
  const frame = (name: string, body: ReactNode, action?: ReactNode, plus?: PlusActions) => (
    <FreshnessContext.Provider value={fresh.value ?? { stale: true, through: null }}>
      <NavigatorFrame
        note={fresh.value && !fresh.value.stale ? ru.mode.liveNote : undefined}
        action={action}
        plus={plus}
        signedOut={!signedIn}
        badge={
          fresh.value && (
            <FreshnessBadge
              onUpdate={() => go("profile", { section: "finance", focus: "accounts" })}
            />
          )
        }
        mode="live"
        onMode={onMode}
        bell={
          signedIn && !session?.back && session?.user.role !== "observer" ? (
            <NotificationBell go={go} />
          ) : undefined
        }
        tab={tab}
        go={go}
        name={name}
        error={
          API_MODE === "mock" ? (
            <p className="nav-warning">{ru.mode.mockWarning}</p>
          ) : meQ.data?.mustChangePassword ? (
            <p className="nav-warning">{ru.privacy.mustChangePassword}</p>
          ) : undefined
        }
        overlay={
          toast && (
            <div className="nav-toast" role="status">
              <Check size={18} />
              {toast}
            </div>
          )
        }
      >
        {body}
      </NavigatorFrame>
    </FreshnessContext.Provider>
  );
  if (!signedIn)
    return frame(
      "",
      <Panel title={ru.auth.title}>
        {(shareWaits || /[?&]shared=1/.test(window.location.search)) && (
          <p>
            <strong>{ru.pwa.signInToImport}</strong>
          </p>
        )}
        <p>{ru.auth.text}</p>
        <div className="nav-actions">
          <a className="nav-primary" href="/login?next=/navigator">
            <LogIn size={17} /> {ru.auth.login}
          </a>
          {demoEnabled() && (
            <button className="nav-secondary" onClick={() => onMode("demo")}>
              {ru.auth.backToDemo}
            </button>
          )}
        </div>
      </Panel>,
    );
  if (results.some((r) => r.isPending) || !features.ready || closed)
    return frame(
      "",
      <Panel title={ru.common.loading}>
        <Loading />
      </Panel>,
    );
  const failed = results.find((r) => r.isError);
  if (failed || !meQ.data)
    return frame(
      "",
      <Panel title={ru.common.loadError}>
        <p role="alert">{failed?.error?.message}</p>
        <button className="nav-secondary" onClick={() => results.forEach((r) => r.refetch())}>
          {ru.common.retry}
        </button>
      </Panel>,
    );
  const me = meQ.data,
    accounts = accQ.data ?? [],
    obligations = obQ.data ?? [],
    incomes = incQ.data ?? [],
    goals: LiveGoal[] = goalQ.data ?? [],
    planned = planQ.data ?? [];
  // one clock with the server: the demo account lives on a fixed date, everyone else in their time zone
  setProfileZone(me.timezone);
  const today = me.pinnedToday ?? todayIn();
  const snap = liveSnapshot({ accounts, obligations, incomes, money: moneyQ.data });
  fresh.value = dataFreshness(accounts, today);
  const props: LiveProps = {
    me,
    accounts,
    obligations,
    incomes,
    goals,
    planned,
    today,
    snap,
    go,
    notify: setToast,
    startTour: tour.start,
  };
  return frame(
    me.name,
    <ExplainContext.Provider value={(id, ref) => setExplained({ id, ref: ref ?? null })}>
      <ReactionLayer reaction={sync.reaction} animate={readAnimations()} onClose={sync.clear} />
      {tab === "home" && <LiveHome {...props} />}
      {tab === "month" && <LivePlanMonth {...props} />}
      {tab === "dates" && <LiveDates {...props} />}
      {tab === "payments" && <LivePlanPayments {...props} />}
      {tab === "goals" && <LiveGoals {...props} />}
      {tab === "transactions" && (
        <LiveTransactions
          {...props}
          sharedFile={shared}
          onSharedTaken={() => setShared(null)}
          importAsk={importAsk}
        />
      )}
      {tab === "forecast" && <LiveForecast {...props} />}
      {tab === "quests" && <LivePath go={go} />}
      {tab === "savings" && <LiveSavingsStart {...props} />}
      {tab === "profile" && <LiveProfile {...props} />}
      {tab === "faq" && <FaqTab />}
      {tab === "more" && <MoreScreen name={me.name} mode="live" onMode={onMode} go={go} />}
      {tab === "explain" && <ExplainView go={go} />}
      <Dialog open={!!explained} onOpenChange={(open) => !open && setExplained(null)}>
        <DialogContent className="navigator nav-dialog" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>{ru.explain.where}</DialogTitle>
          </DialogHeader>
          {explained && (
            <ExplainView
              number={explained}
              go={(to, extra) => {
                setExplained(null);
                go(to, extra);
              }}
            />
          )}
        </DialogContent>
      </Dialog>
      <DayOutlet>{(date, close) => <LiveDay {...props} date={date} onClose={close} />}</DayOutlet>
      <TxDialog
        key={txOpen ? "tx-open" : "tx-closed"}
        tx={null}
        open={txOpen}
        accounts={accounts}
        today={today}
        onClose={() => setTxOpen(false)}
        notify={setToast}
      />
      {tour.open && <Tour go={go} onClose={tour.close} open={features.open} />}
    </ExplainContext.Provider>,
    <div className="nav-page-actions">
      {canImport && (
        <button
          className="nav-secondary nv-import-button"
          aria-label={ru.tools.importButton}
          onClick={startImport}
        >
          <Upload size={18} /> <span className="nav-action-text">{ru.tools.importButton}</span>
        </button>
      )}
      <button className="nav-primary" data-tour="add-operation" onClick={() => setTxOpen(true)}>
        <Plus size={18} /> <span className="nav-action-text">{ru.crud.tx.add}</span>
      </button>
    </div>,
    session?.user.role === "observer"
      ? undefined
      : {
          manual: () => setTxOpen(true),
          statement: canImport ? startImport : undefined,
          recommendStatement: accounts.length === 0,
        },
  );
}
