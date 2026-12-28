import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { signIn, signOut } from "@/shared/lib/auth";
import * as mock from "@/shared/api/mock";
import { api } from "@/shared/api/client";
import { accounts } from "@/shared/api/mock";
import { initialNavigator, type NavigatorState } from "@/shared/lib/navigator";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));
const KEY = "financial-life-navigator-v1";
let values: Map<string, string>;
const store = (s: NavigatorState) => values.set(KEY, JSON.stringify(s));
function storage(map: Map<string, string>) {
  return {
    getItem: (k: string) => map.get(k) ?? null,
    setItem: (k: string, v: string) => void map.set(k, v),
    removeItem: (k: string) => void map.delete(k),
    clear: () => map.clear(),
  };
}
async function show(tab: string, mode: "demo" | "live" = "demo") {
  if (mode === "live") await signIn("mock@example.com");
  window.history.pushState({}, "", `/navigator?mode=${mode}&tab=${tab}`);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  if (mode === "live")
    await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
  else await screen.findByTestId("nav-mode-label");
}
// section.quests is off by default; the tests of the working-mode screen switch it on the way an administrator would
const questsOn = () =>
  vi
    .spyOn(api, "features")
    .mockResolvedValue({ on: { "section.quests": true }, overview: "smart" });
const stations = () =>
  within(screen.getByRole("list", { name: "Станции" }))
    .getAllByRole("listitem")
    .map((li) => `${li.querySelector("strong")!.textContent}:${li.className || "ahead"}`);
const companion = () => document.querySelector(".nv-path .nv-companion");

beforeEach(() => {
  cleanup();
  values = new Map();
  vi.stubGlobal("localStorage", storage(values));
  vi.stubGlobal("sessionStorage", storage(new Map()));
  vi.stubGlobal("scrollTo", () => {});
  mock.pathReset();
  signOut();
});
afterEach(() => vi.restoreAllMocks());

describe("My path", () => {
  it("has four stations, the first unfinished one current, with XP from the app", async () => {
    await show("quests");
    expect(stations()).toEqual(["План:current", "Подписки:ahead", "Резерв:ahead", "Урок:ahead"]);
    expect(screen.getByRole("heading", { name: "Уровень 5" })).toBeInTheDocument();
    expect(screen.getByText("240 из 300 XP до следующего уровня")).toBeInTheDocument();
    expect(companion()).not.toBeNull();
  });
  it("marks stations done out of order and keeps the first unfinished one current", async () => {
    store({ ...initialNavigator(), completed: ["subscriptions", "lesson"] });
    await show("quests");
    expect(stations()).toEqual(["План:current", "Подписки:done", "Резерв:ahead", "Урок:done"]);
  });
  it("fills the station of a finished task without any pop-up reaction", async () => {
    await show("quests");
    fireEvent.click(screen.getAllByRole("button", { name: "Отметить выполнение" })[0]);
    expect(await screen.findByText("Изменения сохранены")).toBeInTheDocument();
    expect(document.querySelector(".nv-reaction")).toBeNull();
    expect(screen.queryByText("Задание выполнено")).toBeNull();
    expect(stations()[0]).toBe("План:done");
  });
  it("shows no celebration dialog for a reached goal, the row keeps the mark", async () => {
    store({
      ...initialNavigator(),
      goals: [
        {
          id: "bike",
          name: "Велосипед",
          target: 50000,
          saved: 40000,
          monthly: 5000,
          kind: "other",
        },
      ],
    });
    await show("goals");
    fireEvent.click(screen.getByRole("button", { name: "Пополнить" }));
    fireEvent.click(screen.getByRole("button", { name: "Подтвердить демоперевод" }));
    expect(await screen.findByText("Цель достигнута")).toBeInTheDocument(); // the goal row keeps the mark
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.querySelector(".nv-reaction")).toBeNull();
  });
  it("stores the animation choice apart from the saved demo", async () => {
    store(initialNavigator());
    const saved = values.get(KEY);
    await show("quests");
    const box = screen.getByRole("checkbox", { name: "Мягкие анимации реакций" });
    expect(box).toBeChecked();
    fireEvent.click(box);
    expect(values.get("navigator-effects-v1")).toBe("off");
    expect(values.get(KEY)).toBe(saved);
    expect(screen.queryByText(/Звук|Шуточные/)).toBeNull();
  });
  it("meets a shortage with a still, kind face and no celebration", async () => {
    store({
      ...initialNavigator(),
      payments: [{ id: "big", name: "Крупный", amount: 500000, firstDate: "2026-12-05" }],
    });
    await show("quests");
    expect(companion()?.getAttribute("class")).toContain("support");
    fireEvent.click(screen.getAllByRole("button", { name: "Отметить выполнение" })[0]);
    expect(await screen.findByText("Изменения сохранены")).toBeInTheDocument();
    expect(document.querySelector(".nv-reaction")).toBeNull();
    fireEvent.click(screen.getAllByRole("button", { name: "Обзор" })[0]);
    expect(document.querySelector(".nv-companion")).toBeNull(); // the overview has no character
  });
  it("shows the five stations of the working mode with XP kept on the server", async () => {
    questsOn();
    mock.pathReset();
    await show("quests", "live");
    await screen.findByRole("heading", { name: /Уровень 1/ });
    expect(stations()).toEqual([
      "Счета:current",
      "Первый план:ahead",
      "Сверка недели:ahead",
      "Резерв:ahead",
      "Итог месяца:ahead",
    ]);
    expect(screen.getByText("0 из 50 XP до следующего уровня")).toBeInTheDocument();
    expect(companion()).not.toBeNull();
  });
  it("passes a station once the data allows it without a pop-up", async () => {
    questsOn();
    mock.pathReset();
    accounts.forEach((a) => Object.assign(a, { confirmed: true }));
    await show("quests", "live");
    await waitFor(() => expect(stations()[0]).toBe("Счета:done"));
    expect(screen.queryByText(/Станция пройдена|Станций пройдено/)).toBeNull();
    expect(screen.getByText("15 XP")).toBeInTheDocument();
  });
  it("hides the companion on the server and keeps the path", async () => {
    questsOn();
    mock.pathReset();
    await show("quests", "live");
    const box = await screen.findByRole("checkbox", { name: "Показывать спутника" });
    expect(box).toBeChecked();
    fireEvent.click(box);
    await waitFor(() => expect(companion()).toBeNull());
    expect(screen.getByRole("heading", { name: /Уровень 1/ })).toBeInTheDocument();
    expect(stations().length).toBe(5);
    expect(box).not.toBeChecked();
  });
});

describe("My path is hidden by default", () => {
  it("is closed in the working mode and is not asked to pay anything", async () => {
    const sync = vi.spyOn(api, "syncPath");
    await show("home", "live");
    await waitFor(() => expect(screen.queryByText("Загрузка")).toBeNull());
    expect(screen.queryByRole("button", { name: /Мой путь/ })).toBeNull();
    expect(sync).not.toHaveBeenCalled();
  });
});

describe("working mode calendar and goals", () => {
  beforeEach(() => accounts.forEach((a) => Object.assign(a, { confirmed: true })));
  it("lists the month's events, which is all a phone shows", async () => {
    await show("calendar", "live");
    const list = await screen.findByRole("heading", { name: "События месяца" });
    const rows = list.closest("section")!.querySelectorAll(".nv-dates li");
    expect(rows.length).toBeGreaterThan(0);
    expect([...rows].some((r) => r.textContent!.includes("ждёт подтверждения"))).toBe(true);
  });
  it("shows goals as rows under their own headings", async () => {
    await show("goals", "live");
    expect(
      await screen.findByRole("heading", { level: 2, name: "Подушка безопасности" }),
    ).toBeInTheDocument();
    expect(document.querySelectorAll(".nv-goal-row").length).toBeGreaterThan(1);
  });
});
