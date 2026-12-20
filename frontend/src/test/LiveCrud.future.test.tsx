import { describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { q } from "@/shared/api/client";
import type { Goal, GoalProjection } from "@/shared/api/types";
import { db, goalView } from "@/shared/api/mock";
import { open, resetLiveCrudBeforeEach } from "@/test/live-crud";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

resetLiveCrudBeforeEach();

/** The goals list as the server would send it (the screen reads `q.goals`). */
function serve(goals: (Goal & { projection: GoalProjection })[]) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  vi.spyOn(q.goals as any, "queryFn").mockResolvedValue(goals);
}

describe("planning the future: a goal card", () => {
  it("shows the server's outlook as it is, without computing it again", async () => {
    // numbers the screen could never derive from target/saved/monthly: it must take them from the projection
    const g = { ...goalView(db.goals[0]), why: "Чтобы родители не платили проценты" };
    serve([
      {
        ...g,
        projection: {
          goalId: g.id,
          etaMonth: "2029-03",
          requiredMonthly: 77_000,
          onTrack: false,
          pace: "actual",
          paceMonthly: 41_500,
          actualMonthly: 41_500,
          actualMonths: 3,
          plannedMonthly: 90_000,
          monthsLeft: 14,
          left: 1_234_567,
          reached: false,
        },
      },
    ]);
    await open("Цели");
    const card = within((await screen.findByRole("heading", { name: g.name })).closest("li")!);
    expect(card.getByText("«Чтобы родители не платили проценты»")).toBeInTheDocument();
    const line = card.getByText(/До цели/);
    expect(line).toHaveTextContent("До цели 1 234 567 ₸");
    expect(line).toHaveTextContent(
      "при нынешнем темпе (в среднем 41 500 ₸ в месяц за 3 мес.) цель будет набрана: март 2029 г.",
    );
    expect(line).toHaveTextContent("чтобы успеть к сроку (декабрь 2027 г.) — 77 000 ₸");
  });

  it("says that there is no date when the pace is 0, instead of making one up", async () => {
    const g = goalView(db.goals[1]);
    serve([
      {
        ...g,
        projection: {
          ...g.projection,
          etaMonth: null,
          onTrack: false,
          pace: "actual",
          paceMonthly: 0,
          actualMonths: 3,
        },
      },
    ]);
    await open("Цели");
    const card = within((await screen.findByRole("heading", { name: g.name })).closest("li")!);
    expect(card.getByText(/при нынешнем темпе дата пока не определена/)).toBeInTheDocument();
  });

  it("writes and clears the personal «зачем» of a goal", async () => {
    await open("Цели");
    const card = within(
      (await screen.findByRole("heading", { name: db.goals[0].name })).closest("li")!,
    );
    fireEvent.click(card.getByRole("button", { name: "Указать назначение" }));
    const field = await screen.findByLabelText(/Назначение цели/);
    fireEvent.change(field, { target: { value: "  Первоначальный взнос за квартиру " } });
    fireEvent.submit(field.closest("form")!);
    await waitFor(() => expect(db.goals[0].why).toBe("Первоначальный взнос за квартиру"));
    expect(await screen.findByText("«Первоначальный взнос за квартиру»")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Изменить назначение" })[0]);
    const again = await screen.findByLabelText(/Назначение цели/);
    fireEvent.change(again, { target: { value: "" } });
    fireEvent.submit(again.closest("form")!);
    await waitFor(() => expect(db.goals[0].why).toBeNull());
  });
});
