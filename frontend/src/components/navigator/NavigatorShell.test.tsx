import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "./Navigator";
vi.mock("@/components/charts", () => ({
  Chart: () => <div>График прогноза</div>,
  baseAxis: () => ({}),
}));
async function show(url = "/navigator?mode=demo") {
  window.history.pushState({}, "", url);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByTestId("nav-mode-label");
}
const nav = (name: string) => within(screen.getByRole("navigation", { name }));
const names = (name: string) =>
  nav(name)
    .getAllByRole("button")
    .map((b) => b.textContent);
const current = (name: string) =>
  nav(name)
    .queryAllByRole("button", { current: "page" })
    .map((b) => b.textContent);

beforeEach(() => {
  cleanup();
  const values = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => void values.set(key, value),
    removeItem: (key: string) => void values.delete(key),
    clear: () => values.clear(),
  });
  vi.stubGlobal("scrollTo", () => {});
});

describe("Navigator shell", () => {
  it("has the five sections in order, with the profile apart from them", async () => {
    await show();
    expect(names("Разделы навигатора")).toEqual(["Обзор", "План", "Операции", "Цели", "Мой путь"]);
    expect(names("Мобильная навигация")).toEqual(["Обзор", "План", "Операции", "Мой путь", "Ещё"]);
    expect(screen.getByRole("button", { name: "Профиль" })).toBeInTheDocument();
  });
  it("opens the FAQ from the side menu and keeps the explanations there", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Вопросы и ответы" }));
    expect(window.location.search).toContain("tab=faq");
    expect(await screen.findByText("Что значит «Можно тратить не больше»?")).toBeInTheDocument();
    expect(screen.getByText(/Это потолок, а не цель/)).toBeInTheDocument();
  });
  it("opens goals and profile from More and marks More as current", async () => {
    await show();
    fireEvent.click(nav("Мобильная навигация").getByRole("button", { name: "Ещё" }));
    const sheet = within(screen.getByRole("dialog"));
    expect(
      sheet
        .getAllByRole("button")
        .map((b) => b.textContent)
        .filter((t) => t !== "Close"),
    ).toEqual(["Цели", "Профиль", "Вопросы и ответы"]);
    fireEvent.click(sheet.getByRole("button", { name: "Цели" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("heading", { level: 1, name: "Цели" })).toBeInTheDocument();
    expect(current("Разделы навигатора")).toEqual(["Цели"]);
    expect(nav("Мобильная навигация").getByRole("button", { name: "Ещё" }).className).toContain(
      "active",
    );
  });
  it("keeps the forecast and decisions inside Plan, without a «More» menu", async () => {
    await show();
    fireEvent.click(nav("Разделы навигатора").getByRole("button", { name: "План" }));
    expect(screen.getByRole("heading", { level: 1, name: "План" })).toBeInTheDocument();
    expect(names("Разделы плана")).toEqual([
      "Месяц",
      "Даты",
      "Платежи и доходы",
      "Прогноз и решения",
    ]);
    expect(current("Разделы плана")).toEqual(["Месяц"]);
    fireEvent.click(nav("Разделы плана").getByRole("button", { name: "Прогноз и решения" }));
    expect(current("Разделы плана")).toEqual(["Прогноз и решения"]);
    expect(current("Разделы навигатора")).toEqual(["План"]);
    expect(current("Мобильная навигация")).toEqual(["План"]);
  });
  it.each([
    ["plan", "План", "Месяц"],
    ["month", "План", "Месяц"],
    ["dates", "План", "Даты"],
    ["payments", "План", "Платежи и доходы"],
    ["calendar", "План", "Даты"],
    ["forecast", "План", "Прогноз и решения"],
    // views folded into others (SoT-018): the old address opens their new place
    ["debts", "План", "Платежи и доходы"],
    ["reserve", "План", "Прогноз и решения"],
    ["scenarios", "План", "Прогноз и решения"],
    ["tree", "План", "Прогноз и решения"],
    ["macro", "План", "Прогноз и решения"],
  ])("opens the old address ?tab=%s inside Plan", async (tab, section, view) => {
    await show(`/navigator?mode=demo&tab=${tab}`);
    expect(current("Разделы навигатора")).toEqual([section]);
    expect(current("Разделы плана")).toEqual([view]);
  });
  it.each([
    ["transactions", "Операции"],
    ["goals", "Цели"],
    ["quests", "Мой путь"],
    ["profile", "Профиль"],
  ])("opens the old address ?tab=%s", async (tab, title) => {
    await show(`/navigator?mode=demo&tab=${tab}`);
    expect(screen.getByRole("heading", { level: 1, name: title })).toBeInTheDocument();
  });
  it("shows the dates as a grid for the old calendar address and switches to the feed", async () => {
    await show("/navigator?mode=demo&tab=calendar");
    const view = within(screen.getByRole("group", { name: "Вид дат" }));
    expect(view.getByRole("button", { name: "Сетка" })).toHaveAttribute("aria-pressed", "true");
    expect(document.querySelector(".nav-calendar")).not.toBeNull();
    fireEvent.click(view.getByRole("button", { name: "Лента" }));
    expect(document.querySelector(".nav-calendar")).toBeNull();
    expect(screen.getByRole("region", { name: "Лента событий" })).toBeInTheDocument();
  });
  it("keeps the mode switch and the mode label outside the sidebar", async () => {
    await show();
    const label = screen.getByTestId("nav-mode-label");
    expect(label).toHaveTextContent("ДЕМО-РЕЖИМ");
    expect(label.closest("aside")).toBeNull();
    expect(screen.getByRole("group", { name: "Режим навигатора" }).closest("aside")).toBeNull();
  });
});
