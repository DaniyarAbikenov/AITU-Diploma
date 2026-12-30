import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { api } from "@/shared/api/client";
import { signIn, signOut } from "@/shared/lib/auth";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График прогноза</div>,
  baseAxis: () => ({}),
}));
async function show(url = "/navigator") {
  await signIn("mock@example.com");
  window.history.pushState({}, "", url);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
}
// section.quests is off by default: an administrator switches «Мой путь» on
const questsOn = () =>
  vi
    .spyOn(api, "features")
    .mockResolvedValue({ on: { "section.quests": true }, overview: "smart" });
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
  vi.restoreAllMocks();
  signOut();
});

describe("Baiyz shell", () => {
  it("has the four sections in order, with the profile apart from them", async () => {
    await show();
    // «Мой путь» is hidden by the switch section.quests
    expect(names("Разделы Baiyz")).toEqual(["Обзор", "План", "Операции", "Цели"]);
    // the «+» between them has a name but no text
    expect(names("Мобильная навигация")).toEqual(["Обзор", "План", "", "Операции", "Ещё"]);
    expect(
      nav("Мобильная навигация").getByRole("button", { name: "Добавить" }),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Меню аккаунта" }));
    expect(screen.getByRole("button", { name: "Профиль" })).toBeInTheDocument();
  });
  it("opens the FAQ from the side menu and keeps the explanations there", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Меню аккаунта" }));
    fireEvent.click(screen.getByRole("button", { name: "Вопросы и ответы" }));
    expect(window.location.search).toContain("tab=faq");
    expect(await screen.findByText("Что значит «Можно тратить не больше»?")).toBeInTheDocument();
    expect(screen.getByText(/Это верхняя граница/)).toBeInTheDocument();
  });
  it("opens «Ещё» as a page, and goals from it with the way back", async () => {
    await show();
    fireEvent.click(nav("Мобильная навигация").getByRole("button", { name: "Ещё" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.location.search).toContain("tab=more");
    expect(screen.getByRole("heading", { level: 1, name: "Ещё" })).toBeInTheDocument();
    const page = within(document.querySelector<HTMLElement>(".nav-more-screen")!);
    for (const name of ["Цели", "Вопросы и ответы"])
      expect(page.getByRole("button", { name })).toBeInTheDocument();
    expect(page.queryByRole("button", { name: "Мой путь" })).toBeNull();
    expect(page.getByRole("link", { name: "Конфиденциальность и согласие" })).toHaveAttribute(
      "href",
      "/privacy",
    );
    expect(page.getByRole("button", { name: "Безопасность" })).toBeInTheDocument();
    fireEvent.click(page.getByRole("button", { name: "Цели" }));
    expect(screen.getByRole("heading", { level: 1, name: "Цели" })).toBeInTheDocument();
    expect(current("Разделы Baiyz")).toEqual(["Цели"]);
    expect(current("Мобильная навигация")).toEqual(["Ещё"]);
    fireEvent.click(screen.getByRole("button", { name: "Ещё", current: false }));
    expect(screen.getByRole("heading", { level: 1, name: "Ещё" })).toBeInTheDocument();
  });
  it.each(["goals", "quests", "profile", "faq", "more"])("marks «Ещё» on ?tab=%s", async (tab) => {
    questsOn();
    await show(`/navigator?tab=${tab}`);
    expect(current("Мобильная навигация")).toEqual(["Ещё"]);
  });
  it("the «+» opens a menu, moves by arrows and closes by Escape", async () => {
    await show();
    const plus = nav("Мобильная навигация").getByRole("button", { name: "Добавить" });
    expect(plus).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(plus);
    expect(plus).toHaveAttribute("aria-expanded", "true");
    const items = screen.getAllByRole("menuitem");
    expect(items.map((x) => x.textContent)).toEqual([
      "Загрузить выпискуPDF банка",
      "Добавить вручнуюоперация за минуту",
    ]);
    expect(items[0]).toHaveFocus();
    fireEvent.keyDown(items[0], { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(plus).toHaveFocus();
    // a tap outside closes it too
    fireEvent.click(plus);
    fireEvent.click(document.querySelector(".nav-plus-veil")!);
    expect(screen.queryByRole("menu")).toBeNull();
    fireEvent.click(plus);
    fireEvent.click(screen.getByRole("menuitem", { name: /Добавить вручную/ }));
    expect(screen.queryByRole("menu")).toBeNull();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
  it("hides the bar while a field has the keyboard", async () => {
    await show();
    const bar = screen.getByRole("navigation", { name: "Мобильная навигация" });
    const field = document.body.appendChild(document.createElement("input"));
    field.focus();
    await waitFor(() => expect(bar.className).toContain("typing"));
    field.blur();
    await waitFor(() => expect(bar.className).not.toContain("typing"));
    field.remove();
  });
  it("keeps the forecast and decisions inside Plan, without a «More» menu", async () => {
    await show();
    fireEvent.click(nav("Разделы Baiyz").getByRole("button", { name: "План" }));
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
    expect(current("Разделы Baiyz")).toEqual(["План"]);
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
    await show(`/navigator?tab=${tab}`);
    expect(current("Разделы Baiyz")).toEqual([section]);
    expect(current("Разделы плана")).toEqual([view]);
  });
  it.each([
    ["transactions", "Операции"],
    ["goals", "Цели"],
    ["quests", "Мой путь"],
    ["profile", "Профиль"],
  ])("opens the old address ?tab=%s", async (tab, title) => {
    questsOn();
    await show(`/navigator?tab=${tab}`);
    expect(screen.getByRole("heading", { level: 1, name: title })).toBeInTheDocument();
  });
  it("shows the dates as a grid for the old calendar address and switches to the feed", async () => {
    await show("/navigator?tab=calendar");
    const view = within(await screen.findByRole("group", { name: "Вид дат" }));
    expect(view.getByRole("button", { name: "Сетка" })).toHaveAttribute("aria-pressed", "true");
    expect(document.querySelector(".nav-calendar")).not.toBeNull();
    fireEvent.click(view.getByRole("button", { name: "Лента" }));
    expect(document.querySelector(".nav-calendar")).toBeNull();
    expect(screen.getByRole("region", { name: "Лента событий" })).toBeInTheDocument();
  });
});
