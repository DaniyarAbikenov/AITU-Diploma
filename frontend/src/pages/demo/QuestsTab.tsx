import { NAV_QUESTS } from "@/shared/lib/navigator";
import { PathScreen } from "@/widgets/path/PathScreen";
import { type DemoTabProps } from "@/shared/model/model";

export function QuestsTab({
  s,
  m,
  open,
  change,
  pending,
  animations,
}: DemoTabProps & { animations: { on: boolean; set: (on: boolean) => void } }) {
  return (
    <PathScreen
      level={{ number: m.level, xp: m.levelXP, of: 300 }}
      done={s.completed}
      companion
      mood={m.deficit > 0 ? "support" : "neutral"}
      pending={pending}
      animations={animations}
      tasks={NAV_QUESTS.map((quest) => ({
        id: quest.id,
        title: quest.title,
        text: quest.text,
        xp: quest.xp,
        done: s.completed.includes(quest.id),
        action: quest.id === "lesson" ? "Пройти урок" : "Отметить выполнение",
        onAction: () =>
          quest.id === "lesson"
            ? open({ type: "lesson" })
            : change({ type: "quest", id: quest.id }),
      }))}
    />
  );
}
