import { ChallengeCard } from "@/features/challenge";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, q } from "@/shared/api/client";
import { Loading } from "@/shared/ui/kit";
import { ru } from "@/shared/i18n/ru";
import { useFeature } from "@/shared/lib/features";
import { readAnimations, saveAnimations } from "@/shared/lib/navigator-effects";
import { type Go, type Tab } from "@/shared/model/model";
import { PathScreen, type PathTask } from "@/widgets/path";

/** Where each station is passed: the view with the action that its condition looks at. */
const WHERE: Record<string, { tab: Tab; extra?: Record<string, string>; action: string }> = {
  accounts: {
    tab: "profile",
    extra: { section: "finance", focus: "accounts" },
    action: "Открыть счета",
  },
  plan: { tab: "payments", extra: { focus: "incomes" }, action: "Открыть платежи и доходы" },
  week: {
    tab: "profile",
    extra: { section: "finance", focus: "accounts" },
    action: "Обновить остатки",
  },
  reserve: {
    tab: "forecast",
    extra: { focus: "forecast-summary" },
    action: "Открыть прогноз и решения",
  },
  month: { tab: "transactions", extra: { focus: "operations" }, action: "Открыть операции" },
};

/** The user's own path: level, XP and stations are kept on the server and paid once per station. */
export function LivePath({ go }: { go: Go }) {
  const qc = useQueryClient(),
    path = useQuery(q.path),
    plan = useQuery(q.moneyPlan),
    challenge = useFeature("challenge"),
    [animations, setAnimations] = useState(readAnimations),
    hide = useMutation({
      mutationFn: (hidden: boolean) => api.setCompanionHidden(hidden),
      onSuccess: (data) => qc.setQueryData(q.path.queryKey, data),
    });
  if (path.isPending) return <Loading />;
  if (path.isError || !path.data)
    return (
      <p role="alert">
        {ru.common.loadError}{" "}
        <button className="nav-secondary" onClick={() => path.refetch()}>
          {ru.common.retry}
        </button>
      </p>
    );
  const p = path.data,
    short = (plan.data?.expected?.deficit ?? 0) > 0,
    tasks: PathTask[] = p.stations.map((s) => ({
      id: s.id,
      title: s.label,
      text: s.hint,
      xp: s.xp,
      done: s.status === "done",
      action: WHERE[s.id]?.action ?? "Открыть",
      onAction: () => go(WHERE[s.id]?.tab ?? "home", WHERE[s.id]?.extra),
    }));
  return (
    <div className="nv-path-page">
      {challenge && <ChallengeCard />}
      <PathScreen
        level={{ number: p.level, xp: p.levelXp, of: p.levelSize }}
        total={p.xp}
        stations={p.stations}
        done={p.stations.filter((s) => s.status === "done").map((s) => s.id)}
        tasks={tasks}
        note={false}
        today={{ today: p.today, xp: p.todayXp, cap: p.capXp, yesterday: p.yesterday }}
        companion={!p.companionHidden}
        mood={short ? "support" : "neutral"}
        pending={hide.isPending}
        animations={{
          on: animations,
          set: (on) => {
            setAnimations(on);
            saveAnimations(on);
          },
        }}
        companionToggle={{ on: !p.companionHidden, set: (on) => hide.mutate(!on) }}
      />
    </div>
  );
}
