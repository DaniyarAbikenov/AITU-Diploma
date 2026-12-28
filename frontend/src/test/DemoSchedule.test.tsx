import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { mutateNavigator, readNavigator } from "@/shared/api/navigator-store";
import { initialNavigator, type NavigatorState } from "@/shared/lib/navigator";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График прогноза</div>,
  baseAxis: () => ({}),
}));
const KEY = "financial-life-navigator-v1";
const store = (s: unknown) => window.localStorage.setItem(KEY, JSON.stringify(s));
async function show() {
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByRole("heading", { name: "Можно тратить" });
}
const text = (el: Element | null) => (el?.textContent ?? "").replace(/\s+/g, " ").trim();
const card = () => text(document.querySelector(".nv-hero"));
const stops = () =>
  [...document.querySelectorAll(".nv-stops li")].map((li) => {
    const what = li.querySelector(".what")!.cloneNode(true) as Element;
    what.querySelector("em")?.remove(); // the «payday» badge is a mark, not part of the name
    return [
      li.querySelector<HTMLElement>(".when")?.dataset.when ?? "",
      text(what),
      text(li.querySelector(".body > strong")),
    ].join("|");
  });
const explain = () => {
  fireEvent.click(screen.getByRole("button", { name: "Как мы это посчитали?" }));
  const dialog = screen.getByRole("dialog");
  const rows = [...dialog.querySelectorAll(".nav-formula > div")].map((row) =>
    [...row.children].map(text),
  );
  const all = text(dialog);
  fireEvent.click(within(dialog).getByRole("button", { name: /close|закрыть/i }));
  return { rows, all };
};
const calendarRows = () => {
  fireEvent.click(screen.getAllByRole("button", { name: "План" })[0]);
  const plan = within(screen.getByRole("navigation", { name: "Разделы плана" }));
  fireEvent.click(plan.getByRole("button", { name: "Даты" }));
  return [...document.querySelectorAll(".nv-month-events .nv-dates li")].map(text);
};

beforeEach(() => {
  cleanup();
  const values = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => {
      values.set(key, value);
    },
    removeItem: (key: string) => {
      values.delete(key);
    },
    clear: () => values.clear(),
  });
});

describe("Card, explanation and calendar use one schedule", () => {
  it("renders the same payments and remainder in all three places", async () => {
    await show();
    expect(card()).toContain("10 967 ₸");
    expect(card()).toContain("в день");
    expect(card()).toContain("до 24 декабря включительно · 28 дней");
    expect(card()).toContain("Взносы на цели не вычтены.");
    expect(stops()).toEqual([
      "Сегодня, 27 ноября|На счёте|485 000 ₸",
      "5 декабря · ближайший платёж|Аренда|−145 000 ₸",
      "10 декабря|Коммунальные услуги|−32 900 ₸",
      "25 декабря · в лимит не входит|Зарплата|+550 000 ₸",
    ]);
    expect(card()).toContain("485 000 ₸ на счёте − 177 900 ₸ платежей = 307 100 ₸ на 28 дней");
    expect(explain().rows).toEqual([
      ["На текущем счёте", "485 000 ₸"],
      ["5 декабря · Аренда", "−145 000 ₸"],
      ["10 декабря · Коммунальные услуги", "−32 900 ₸"],
      ["Платежи по 24 декабря", "−177 900 ₸"],
      ["Остаток после платежей", "307 100 ₸"],
      ["Дней по 24 декабря включительно", "28 дней"],
      ["Можно тратить в день", "10 967 ₸"],
    ]);
    const [rent, utilities, salary] = calendarRows();
    expect(rent).toMatch(/Аренда.*5 декабря.*340 000 ₸.*−145 000 ₸/);
    expect(utilities).toMatch(/Коммунальные услуги.*10 декабря.*307 100 ₸.*−32 900 ₸/);
    expect(salary).toMatch(/Зарплата.*25 декабря.*857 100 ₸.*550 000 ₸/);
  });
  it("changes all three when the stored schedule changes", async () => {
    store({
      ...initialNavigator(),
      nextSalaryDate: "2026-12-20",
      payments: [{ id: "loan", name: "Рассрочка", amount: 25000, firstDate: "2026-12-03" }],
    } satisfies NavigatorState);
    await show();
    expect(card()).toContain("20 000 ₸");
    expect(card()).toContain("23 дня");
    expect(stops()[1]).toBe("3 декабря · ближайший платёж|Рассрочка|−25 000 ₸");
    const { rows } = explain();
    expect(rows).toContainEqual(["3 декабря · Рассрочка", "−25 000 ₸"]);
    expect(rows).toContainEqual(["Остаток после платежей", "460 000 ₸"]);
    const events = calendarRows();
    expect(events[0]).toMatch(/Рассрочка.*3 декабря.*460 000 ₸.*−25 000 ₸/);
    expect(events[1]).toMatch(/Зарплата.*20 декабря/);
  });
});

describe("Next payment on the route", () => {
  it("sums the payments of the nearest day and marks one due today", async () => {
    store({
      ...initialNavigator(),
      payments: [
        { id: "later", name: "Позже", amount: 9000, firstDate: "2026-12-01" },
        { id: "a", name: "Интернет", amount: 7000, firstDate: "2026-11-27" },
        { id: "b", name: "Связь", amount: 3000, firstDate: "2026-11-27" },
      ],
    });
    await show();
    expect(stops().slice(1, 3)).toEqual([
      "Сегодня, 27 ноября · ближайшие платежи|Интернет и ещё 1|−10 000 ₸",
      "1 декабря|Позже|−9 000 ₸",
    ]);
  });
});

describe("Many payment days", () => {
  it("draws the three nearest days and folds the rest into one stop with their total", async () => {
    store({
      ...initialNavigator(),
      payments: [1, 2, 3, 4, 5].map((n) => ({
        id: `p${n}`,
        name: `Платёж ${n}`,
        amount: n * 1000,
        firstDate: `2026-12-0${n}`,
      })),
    });
    await show();
    expect(stops()).toHaveLength(6);
    expect(stops()[4]).toBe("4 декабря – 5 декабря|Ещё платежи: 2|−9 000 ₸");
    fireEvent.click(screen.getByRole("button", { name: "Ещё платежи: 2" }));
    expect(text(screen.getByRole("dialog"))).toContain("5 декабря · Платёж 5");
  });
});

describe("Not enough money", () => {
  it("says how much is missing on every screen", async () => {
    store({
      ...initialNavigator(),
      payments: [{ id: "big", name: "Крупный платёж", amount: 500000, firstDate: "2026-12-05" }],
    });
    await show();
    expect(card()).toContain("0 ₸");
    expect(card()).toContain("Не хватает 15 000 ₸ на платежи за этот срок.");
    expect(stops()[1]).toBe("5 декабря · ближайший платёж|Крупный платёж|−500 000 ₸");
    expect(card()).toContain("500 000 ₸ платежей: не хватает 15 000 ₸");
    expect(card()).not.toContain("из этой суммы");
    expect(explain().rows).toContainEqual(["Не хватает на платежи", "15 000 ₸"]);
    expect(calendarRows()[0]).toContain("−15 000 ₸");
    expect(screen.getByText(/возникает кассовый разрыв/)).toBeInTheDocument();
    expect(document.querySelector(".nav-calendar .risk-day")).not.toBeNull();
  });
});

describe("No payments", () => {
  it("states that the schedule is empty instead of implying reserved obligations", async () => {
    store({ ...initialNavigator(), payments: [] });
    await show();
    expect(card()).toContain("17 321 ₸");
    expect(card()).toContain("до 24 декабря включительно");
    expect(card()).toContain("В расписании нет платежей за этот срок.");
    expect(card()).not.toContain("ближайш");
    expect(explain().rows).toContainEqual(["Платежи по 24 декабря", "нет в расписании"]);
    expect(calendarRows()).toHaveLength(1);
    expect(screen.getByText(/Обязательных платежей в расписании за этот период нет/)).toBeVisible();
  });
});

describe("Demo saved in the version 1 format", () => {
  const { payments: _p, nextSalaryDate: _d, version: _v, ...rest } = initialNavigator();
  const v1 = {
    ...rest,
    version: 1,
    committed: 137800,
    daysToSalary: 28,
    name: "Моё имя",
    completed: ["plan"],
    dismissed: true,
    transactions: [
      {
        id: "own",
        date: "2026-11-27",
        name: "Своя операция",
        amount: 5000,
        category: "Другое",
        kind: "expense",
      },
      ...rest.transactions,
    ],
  };
  it("keeps the user's data and gets the dated schedule", async () => {
    store(v1);
    const s = readNavigator();
    expect(s).toMatchObject({
      version: 2,
      name: "Моё имя",
      completed: ["plan"],
      dismissed: true,
      nextSalaryDate: "2026-12-25",
    });
    expect(s.transactions).toEqual(v1.transactions);
    expect(s.goals).toEqual(v1.goals);
    expect(s.payments).toEqual(initialNavigator().payments);
    expect(s).not.toHaveProperty("committed");
    expect(s).not.toHaveProperty("daysToSalary");
    await show();
    expect(screen.getByText("Своя операция")).toBeInTheDocument();
    expect(card()).toContain("10 789 ₸");
  });
  it("is written back as version 2 on the next change", () => {
    store(v1);
    mutateNavigator({ type: "dismiss" });
    const saved = JSON.parse(window.localStorage.getItem(KEY)!);
    expect(saved.version).toBe(2);
    expect(saved).not.toHaveProperty("committed");
    expect(saved.transactions).toEqual(v1.transactions);
    expect(readNavigator()).toEqual(saved);
  });
});

describe("Damaged storage", () => {
  it.each([
    ["not JSON", "{oops"],
    [
      "a salary date that is not in the future",
      { ...initialNavigator(), nextSalaryDate: "2026-11-27" },
    ],
    ["an impossible date", { ...initialNavigator(), nextSalaryDate: "2026-12-32" }],
    ["no schedule", { ...initialNavigator(), payments: undefined }],
  ])("reports %s in plain words", (_, value) => {
    window.localStorage.setItem(KEY, typeof value === "string" ? value : JSON.stringify(value));
    expect(() => readNavigator()).toThrow("Сохранённое демо повреждено");
  });
});
