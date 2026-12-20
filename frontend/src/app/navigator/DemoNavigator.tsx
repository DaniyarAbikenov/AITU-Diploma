import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Compass, Plus } from "lucide-react";
import { ru } from "@/shared/i18n/ru";
import { askConfirm } from "@/shared/ui/confirm-dialog";
import { api, q } from "@/shared/api/client";
import { Loading } from "@/shared/ui/kit";
import { navMetrics, type NavigatorAction, type NavigatorState } from "@/shared/lib/navigator";
import { readAnimations, saveAnimations } from "@/shared/lib/navigator-effects";
import { reactionFor, type Reaction } from "@/shared/lib/navigator-reactions";
import { DayOutlet } from "@/entities/day/DayDialog";
import { ReactionLayer } from "@/widgets/reaction/ReactionLayer";
import { NavigatorDialog } from "@/pages/demo/NavigatorDialog";
import { NavigatorFrame, type NavMode } from "@/widgets/shell/NavigatorFrame";
import { MoreScreen } from "@/pages/more/MoreScreen";
import { type Go, type Modal } from "@/shared/model/model";
import { useUrlTab } from "@/shared/routing/url-state";
import { FaqTab } from "@/pages/faq/FaqTab";
import { DemoDates } from "@/pages/demo/DemoDates";
import { ForecastTab } from "@/pages/demo/ForecastTab";
import { GoalsTab } from "@/pages/demo/GoalsTab";
import { DemoDay } from "@/pages/demo/DemoDay";
import { HomeTab } from "@/pages/demo/HomeTab";
import { DemoPlanMonth } from "@/pages/demo/PlanTab";
import { ProfileTab } from "@/pages/demo/ProfileTab";
import { QuestsTab } from "@/pages/demo/QuestsTab";
import { TransactionsTab } from "@/pages/demo/TransactionsTab";
import "@/shared/styles/navigator.css";

/** Demo mode: the fictional user from localStorage on a fixed date. Never mixed with real data. */
export function DemoNavigator({ onMode }: { onMode: (m: NavMode) => void }) {
  const query = useQuery(q.navigator),
    qc = useQueryClient();
  const [tab, setTab] = useUrlTab(),
    [modal, setModal] = useState<Modal>(null),
    [toast, setToast] = useState(""),
    [reaction, setReaction] = useState<Reaction | null>(null),
    [animations, setAnimations] = useState(true),
    [formError, setFormError] = useState("");
  const [search, setSearch] = useState(""),
    [filter, setFilter] = useState("all"),
    [months, setMonths] = useState(12),
    [lost, setLost] = useState(0),
    [extra, setExtra] = useState(0),
    [monthOffset, setMonthOffset] = useState(0),
    [lessonChoice, setLessonChoice] = useState<number | null>(null);
  useEffect(() => {
    const sync = () => qc.invalidateQueries({ queryKey: ["navigator"] });
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, [qc]);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 4500);
    return () => clearTimeout(timer);
  }, [toast]);
  useEffect(() => setAnimations(readAnimations()), []);
  const mutate = useMutation({
    mutationFn: api.updateNavigator,
    onSuccess: (state, action) => {
      const before = qc.getQueryData<NavigatorState>(["navigator"]);
      const next = before ? reactionFor(before, state, action) : null;
      qc.setQueryData(["navigator"], state);
      setModal(null);
      setReaction(next);
      // a reaction says what happened; the plain confirmation covers everything else
      setToast(next ? "" : "Изменения сохранены");
      setFormError("");
    },
    onError: (e) => setFormError(e.message),
  });
  const reset = useMutation({
    mutationFn: api.resetNavigator,
    onSuccess: (state) => {
      qc.setQueryData(["navigator"], state);
      setModal(null);
      setTab("home");
      setReaction(null);
      setToast("Демо восстановлено");
    },
    onError: (e) => setFormError(e.message),
  });
  const open = (m: Modal) => {
    setFormError("");
    setLessonChoice(null);
    setModal(m);
  };
  const go: Go = (t, extra) => {
    setTab(t, extra);
    setFormError("");
    if (!extra?.focus) window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const change = (a: NavigatorAction) => mutate.mutate(a);
  if (query.isPending)
    return (
      <div className="navigator">
        <main className="nav-loading">
          <Compass size={38} />
          <h1>Готовим ваш финансовый обзор</h1>
          <Loading />
        </main>
      </div>
    );
  if (query.isError || !query.data)
    return (
      <div className="navigator">
        <main className="nav-loading">
          <h1>Не удалось открыть демо</h1>
          <p role="alert">{query.error?.message}</p>
          <button onClick={() => query.refetch()}>Повторить</button>
          <button
            onClick={async () => {
              if (await askConfirm("Сбросить сохранённые данные только этого демо?"))
                reset.mutate();
            }}
          >
            Восстановить демоданные
          </button>
          {formError && <p role="alert">{formError}</p>}
        </main>
      </div>
    );
  const s = query.data,
    m = navMetrics(s);
  const props = { s, m, open, go, change, pending: mutate.isPending };
  return (
    <NavigatorFrame
      mode="demo"
      onMode={onMode}
      tab={tab}
      go={go}
      name={s.name}
      plus={{ manual: () => open({ type: "transaction" }) }}
      action={
        <button className="nav-primary" onClick={() => open({ type: "transaction" })}>
          <Plus size={18} /> <span className="nav-action-text">Добавить операцию</span>
        </button>
      }
      error={
        formError &&
        !modal && (
          <p className="nav-error" role="alert">
            {formError}
          </p>
        )
      }
      overlay={
        <>
          {toast && (
            <div className="nav-toast" role="status">
              <Check size={18} />
              {toast}
            </div>
          )}
          <ReactionLayer
            reaction={reaction}
            animate={animations}
            onClose={() => setReaction(null)}
          />
          <DayOutlet>
            {(date, close) => <DemoDay s={s} open={open} date={date} onClose={close} />}
          </DayOutlet>
          <NavigatorDialog
            {...props}
            modal={modal}
            setModal={setModal}
            formError={formError}
            lessonChoice={lessonChoice}
            setLessonChoice={setLessonChoice}
            onReset={() => reset.mutate()}
            resetPending={reset.isPending}
          />
        </>
      }
    >
      {tab === "home" && <HomeTab {...props} />}
      {tab === "month" && <DemoPlanMonth s={s} go={go} />}
      {tab === "dates" && <DemoDates state={s} offset={monthOffset} onOffset={setMonthOffset} />}
      {tab === "goals" && <GoalsTab {...props} animate={animations} />}
      {tab === "transactions" && (
        <TransactionsTab
          {...props}
          search={search}
          setSearch={setSearch}
          filter={filter}
          setFilter={setFilter}
        />
      )}
      {tab === "forecast" && (
        <ForecastTab
          {...props}
          months={months}
          setMonths={setMonths}
          lost={lost}
          setLost={setLost}
          extra={extra}
          setExtra={setExtra}
        />
      )}
      {tab === "quests" && (
        <QuestsTab
          {...props}
          animations={{
            on: animations,
            set: (on) => {
              setAnimations(on);
              saveAnimations(on);
            },
          }}
        />
      )}
      {tab === "profile" && <ProfileTab {...props} />}
      {tab === "faq" && <FaqTab />}
      {tab === "more" && <MoreScreen name={s.name} mode="demo" onMode={onMode} go={go} />}
      {tab === "payments" && (
        <div className="nav-panel">
          <p>{ru.demoOnlyLive}</p>
          <button className="nav-primary" onClick={() => onMode("live")}>
            {ru.mode.live}
          </button>
        </div>
      )}
    </NavigatorFrame>
  );
}
