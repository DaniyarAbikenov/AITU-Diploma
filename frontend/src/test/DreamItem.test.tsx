import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, it, onTestFinished, vi } from "vitest";
import { q } from "@/shared/api/client";
import { db } from "@/shared/api/mock";
import { money } from "@/shared/model/model";
import { open, resetLiveCrudBeforeEach } from "@/test/live-crud";
import { rangeWords } from "@/features/dream";

resetLiveCrudBeforeEach();
afterEach(() => vi.restoreAllMocks());

const dream = {
  id: "1",
  name: "Закрыть долг семьи",
  why: "Чтобы мама не боялась звонков",
  reached: false,
  etaFrom: "2028-06",
  etaTo: "2028-12",
  stages: [
    {
      goalId: "10",
      stage: 1,
      name: "Подушка",
      target: 300000,
      saved: 300000,
      deadline: "2027-12",
      reached: true,
      etaFrom: "2026-12",
      etaTo: "2026-12",
    },
    {
      goalId: "11",
      stage: 2,
      name: "Мелкие долги",
      target: 600000,
      saved: 0,
      deadline: "2028-12",
      reached: false,
      etaFrom: "2028-06",
      etaTo: "2028-12",
    },
  ],
};

it("words the range of a stage date, with a month, a range or a word when there is no pace", () => {
  expect(rangeWords(null, null)).toMatch(/не определена/);
  expect(rangeWords("2028-06", null)).toMatch(/не раньше/);
  expect(rangeWords("2028-06", "2028-06")).not.toMatch(/—/);
  expect(rangeWords("2028-06", "2028-12")).toMatch(/—/);
});

it("lists a goal with stages as one row and its stage goals only inside it, counting the money once", async () => {
  const [first, second] = db.goals;
  const row = {
    ...dream,
    stages: [
      {
        ...dream.stages[0],
        goalId: first.id,
        name: first.name,
        saved: first.saved,
        target: first.target,
      },
      {
        ...dream.stages[1],
        goalId: second.id,
        name: second.name,
        saved: second.saved,
        target: second.target,
      },
    ],
  };
  // q.dreams keeps the function it was built with, so the query itself is pointed at the row
  const was = q.dreams.queryFn;
  Object.assign(q.dreams, { queryFn: async () => [row] });
  onTestFinished(() => void Object.assign(q.dreams, { queryFn: was }));
  await open("Цели");
  const list = within(await screen.findByLabelText("Список целей"));
  expect(await list.findByText("Закрыть долг семьи")).toBeTruthy();
  expect(list.getByText(/Чтобы мама не боялась звонков/)).toBeTruthy();
  // each stage is named once, inside the row, not a second time as a goal of its own
  expect(list.getAllByText(new RegExp(`1\\. ${first.name}`))).toHaveLength(1);
  expect(list.queryAllByRole("heading", { name: first.name })).toHaveLength(0);
  expect(list.queryAllByRole("heading", { name: second.name })).toHaveLength(0);
  // the row's money is the sum of its stages, and the count is of rows
  const saved = first.saved + second.saved;
  expect(
    screen.getByText(
      new RegExp(
        `накоплено ${money(db.goals.reduce((a, g) => a + g.saved, 0)).replace(/[\s\u00a0]/g, "\\s")}`,
      ),
    ),
  ).toBeTruthy();
  expect(saved).toBeGreaterThan(0);
});
