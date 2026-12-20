import { describe, expect, it } from "vitest";
import {
  initialNavigator,
  updateNavigator,
  type NavigatorAction,
  type NavigatorState,
} from "./navigator";
import { reactionFor } from "./navigator-reactions";

const react = (state: NavigatorState, action: NavigatorAction) =>
  reactionFor(state, updateNavigator(state, action), action);
const after = (state: NavigatorState, ...actions: NavigatorAction[]) =>
  actions.reduce(updateNavigator, state);
const quest = (id: string): NavigatorAction => ({ type: "quest", id });

describe("Reactions to significant events", () => {
  it("answers a finished task, and says the new level when the task brings one", () => {
    const s = initialNavigator();
    expect(react(s, quest("plan"))).toMatchObject({ kind: "quest", title: "Задание выполнено" });
    // 240 + 20 + 20 + 15 = 295, the next task crosses 300
    const nearly = after(s, quest("plan"), quest("subscriptions"), quest("lesson"));
    const ready = after(nearly, { type: "transfer", goalId: "reserve", amount: 10000 });
    expect(react(ready, quest("reserve"))).toMatchObject({
      kind: "level",
      title: "Новый уровень: 6",
    });
  });
  it("stays silent when a finished task is marked again", () => {
    const s = after(initialNavigator(), quest("plan"));
    expect(react(s, quest("plan"))).toBeNull();
  });
  it("tells a top-up from reaching the goal", () => {
    expect(
      react(initialNavigator(), { type: "transfer", goalId: "reserve", amount: 10000 }),
    ).toMatchObject({ kind: "topup" });
    const s = after(initialNavigator(), {
      type: "goal",
      name: "Велосипед",
      target: 50000,
      monthly: 10000,
    });
    const id = s.goals.at(-1)!.id;
    expect(react(s, { type: "transfer", goalId: id, amount: 50000 })).toMatchObject({
      kind: "reached",
      title: "Цель достигнута",
    });
  });
  it("keeps adding operations quiet", () => {
    const s = initialNavigator();
    expect(
      react(s, {
        type: "transaction",
        entry: { name: "Кофе", amount: 100, date: "2026-11-27", category: "Кафе", kind: "expense" },
      }),
    ).toBeNull();
    expect(react(s, { type: "delete", id: "t1" })).toBeNull();
    expect(react(s, { type: "dismiss" })).toBeNull();
  });
  it("shows no reaction while money is short, even for a reached goal", () => {
    const s = after(initialNavigator(), {
      type: "goal",
      name: "Крупная",
      target: 400000,
      monthly: 10000,
    });
    // 485 000 - 400 000 leaves less than the 177 900 of payments
    expect(react(s, { type: "transfer", goalId: s.goals.at(-1)!.id, amount: 400000 })).toBeNull();
  });
});
