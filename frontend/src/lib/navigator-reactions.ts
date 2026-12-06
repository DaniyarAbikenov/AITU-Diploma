/** Which action deserves a reaction. Pure: derived from the state before and after, nothing is stored. */
import { NAV_QUESTS, navMetrics, type NavigatorAction, type NavigatorState } from "./navigator";

export type Reaction = {
  /** "reached" is the only one that asks to be closed; the rest pass by themselves. */
  kind: "reached" | "level" | "quest" | "topup";
  title: string;
  text: string;
};

export function reactionFor(
  before: NavigatorState,
  after: NavigatorState,
  action: NavigatorAction,
): Reaction | null {
  const m = navMetrics(after);
  // A shortage is not a moment for a character or an animation, whatever caused it.
  if (m.deficit > 0) return null;
  if (action.type === "transfer") {
    const goal = after.goals.find((g) => g.id === action.goalId);
    if (!goal) return null;
    const was = before.goals.find((g) => g.id === action.goalId)?.saved ?? 0;
    return was < goal.target && goal.saved >= goal.target
      ? {
          kind: "reached",
          title: "Цель достигнута",
          text: `«${goal.name}» — нужная сумма накоплена.`,
        }
      : { kind: "topup", title: "Цель пополнена", text: `«${goal.name}» стала ближе.` };
  }
  if (action.type === "quest") {
    const quest = NAV_QUESTS.find((q) => q.id === action.id);
    if (!quest || before.completed.includes(quest.id) || !after.completed.includes(quest.id))
      return null;
    return m.level > navMetrics(before).level
      ? { kind: "level", title: `Новый уровень: ${m.level}`, text: `+${quest.xp} XP` }
      : { kind: "quest", title: "Задание выполнено", text: `+${quest.xp} XP · ${quest.title}` };
  }
  // adding, editing and deleting operations stay quiet
  return null;
}
