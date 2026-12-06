import { useQuery } from "@tanstack/react-query";
import { q } from "@/api/client";
import { ru } from "@/i18n/ru";
import { PathScreen } from "../screens/PathScreen";

/** The same path without progress: tasks and XP are not stored for the user's own data yet. */
export function LivePath() {
  const plan = useQuery(q.moneyPlan);
  return (
    <PathScreen
      unavailable={ru.live.quests.empty}
      done={[]}
      tasks={[]}
      companion={!((plan.data?.expected?.deficit ?? 0) > 0)}
    />
  );
}
