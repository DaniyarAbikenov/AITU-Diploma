import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "./Navigator";
vi.mock("@/components/charts", () => ({
  Chart: () => <div>График прогноза</div>,
  baseAxis: () => ({}),
}));
async function show(url = "/navigator?mode=demo") {
  window.history.replaceState(null, "", url);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByTestId("nav-mode-label");
}
const params = () => new URLSearchParams(window.location.search);
const plan = (name: string) => {
  const bar = within(screen.getByRole("navigation", { name: "Разделы плана" }));
  // the less used views sit behind "Ещё"
  if (!bar.queryByRole("button", { name }))
    fireEvent.click(bar.getByRole("button", { name: "Ещё" }));
  fireEvent.click(bar.getByRole("button", { name }));
};
const side = (name: string) =>
  fireEvent.click(
    within(screen.getByRole("navigation", { name: "Разделы навигатора" })).getByRole("button", {
      name,
    }),
  );
const open = () =>
  within(screen.getByRole("navigation", { name: "Разделы плана" }))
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

describe("the open view is kept in the address", () => {
  it("writes the section and the plan view into ?tab= and keeps the mode", async () => {
    await show();
    side("План");
    expect(params().get("tab")).toBe("month");
    plan("Платежи и доходы");
    expect(params().get("tab")).toBe("payments");
    expect(params().get("mode")).toBe("demo");
    side("Цели");
    expect(params().get("tab")).toBe("goals");
    expect(screen.getByRole("heading", { level: 1, name: "Цели" })).toBeInTheDocument();
  });
  it("opens the view named in the address and shows it after a reload", async () => {
    await show("/navigator?mode=demo&tab=dates");
    expect(open()).toEqual(["Даты"]);
    cleanup();
    await show(window.location.pathname + window.location.search);
    expect(open()).toEqual(["Даты"]);
  });
  it("goes back and forward between views with the browser buttons", async () => {
    await show();
    side("План");
    plan("Даты");
    plan("Долги");
    expect(open()).toEqual(["Долги"]);
    act(() => window.history.back());
    await waitFor(() => expect(open()).toEqual(["Даты"]));
    act(() => window.history.back());
    await waitFor(() => expect(open()).toEqual(["Месяц"]));
    act(() => window.history.forward());
    await waitFor(() => expect(open()).toEqual(["Даты"]));
    expect(params().get("tab")).toBe("dates");
  });
  it("keeps the dates layout in ?view= without adding history entries and drops it elsewhere", async () => {
    await show("/navigator?mode=demo&tab=dates");
    const length = window.history.length;
    const layout = within(screen.getByRole("group", { name: "Вид дат" }));
    fireEvent.click(layout.getByRole("button", { name: "Лента" }));
    expect(params().get("view")).toBe("feed");
    fireEvent.click(layout.getByRole("button", { name: "Сетка" }));
    expect(params().get("view")).toBe("grid");
    expect(window.history.length).toBe(length);
    plan("Долги");
    expect(params().has("view")).toBe(false);
  });
  it("opens the dates layout named in ?view=", async () => {
    await show("/navigator?mode=demo&tab=dates&view=feed");
    const layout = within(screen.getByRole("group", { name: "Вид дат" }));
    expect(layout.getByRole("button", { name: "Лента" })).toHaveAttribute("aria-pressed", "true");
  });
  it("rewrites the old addresses to the current ones", async () => {
    await show("/navigator?mode=demo&tab=plan");
    await waitFor(() => expect(params().get("tab")).toBe("month"));
    expect(open()).toEqual(["Месяц"]);
    cleanup();
    await show("/navigator?mode=demo&tab=calendar");
    await waitFor(() => expect(params().get("tab")).toBe("dates"));
    expect(params().get("view")).toBe("grid");
    expect(open()).toEqual(["Даты"]);
  });
  it("falls back to the overview for an unknown tab", async () => {
    await show("/navigator?mode=demo&tab=nonsense");
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Разделы плана" })).toBeNull();
  });
  it("keeps the chosen mode in the address and the view across the switch", async () => {
    await show("/navigator?mode=demo&tab=goals");
    fireEvent.click(
      within(screen.getByRole("group", { name: "Режим навигатора" })).getByRole("button", {
        name: "Мои данные",
      }),
    );
    expect(params().get("mode")).toBe("live");
    expect(params().get("tab")).toBe("goals");
  });
});
