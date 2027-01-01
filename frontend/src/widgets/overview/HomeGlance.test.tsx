// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { HomeUpcoming, HomeWeek } from "./HomeGlance";
import type { EventData } from "@/entities/plan";

afterEach(cleanup);

const week = [10, 11, 12, 13, 14, 15, 16].map((d, i) => ({
  date: `2026-12-${d}`,
  amount: i === 2 ? 20_000 : 1_000,
}));

describe("the week of spending", () => {
  it("adds up the days and counts those over the limit", () => {
    render(<HomeWeek week={week} limit={10_000} asOf="2026-12-16" />);
    expect(screen.getByRole("heading", { name: "7 дней" })).toBeInTheDocument();
    expect(screen.getByText(/26\s000\s₸/)).toBeInTheDocument();
    expect(screen.getByText(/дней выше него: 1/)).toBeInTheDocument();
  });
  it("says up to which day it looks when the data is older", () => {
    render(<HomeWeek week={week} limit={null} asOf="2026-12-20" />);
    expect(screen.getByRole("heading", { name: "7 дней до 16 дек" })).toBeInTheDocument();
  });
});

describe("what comes next", () => {
  const data = {
    today: "2026-12-16",
    obligations: [],
    incomes: [],
    snap: { unlocks: [] },
    planned: [
      {
        id: "1",
        name: "Курсы",
        dueOn: "2026-12-20",
        direction: "expense",
        status: "planned",
        amount: 5_000,
        left: 5_000,
        currency: "KZT",
      },
      {
        id: "2",
        name: "Подарок",
        dueOn: "2026-12-19",
        direction: "income",
        status: "planned",
        amount: 7_000,
        left: 7_000,
        currency: "KZT",
      },
    ],
  } as unknown as EventData;

  it("lists the coming items and leaves out the income the hero already shows", () => {
    render(<HomeUpcoming data={data} shown={["2026-12-19"]} onAll={() => {}} onAdd={() => {}} />);
    expect(screen.getByText("Курсы")).toBeInTheDocument();
    expect(screen.queryByText("Подарок")).toBeNull();
  });
  it("does not repeat the salary of the hero when it comes before a day off", () => {
    const incomes = [
      {
        id: "3",
        name: "Оклад",
        dayOfMonth: 20,
        amount: 9_000,
        currency: "KZT",
        confirmed: true,
        paidOn: { "2026-12": "2026-12-18" },
      },
    ];
    const row = { ...data, incomes } as unknown as EventData;
    render(<HomeUpcoming data={row} shown={["2026-12-20"]} onAll={() => {}} onAdd={() => {}} />);
    // the next one, on 20 January, stays
    expect(screen.getAllByText("Оклад")).toHaveLength(1);
  });
});
