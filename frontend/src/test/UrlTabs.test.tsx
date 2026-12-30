import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { signIn, signOut } from "@/shared/lib/auth";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График прогноза</div>,
  baseAxis: () => ({}),
}));
async function show(url = "/navigator") {
  await signIn("mock@example.com");
  window.history.replaceState(null, "", url);
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
}
const params = () => new URLSearchParams(window.location.search);
const plan = (name: string) => {
  const bar = within(screen.getByRole("navigation", { name: "Разделы плана" }));
  fireEvent.click(bar.getByRole("button", { name }));
};
const side = (name: string) =>
  fireEvent.click(
    within(screen.getByRole("navigation", { name: "Разделы Baiyz" })).getByRole("button", {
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
  signOut();
});

describe("the open view is kept in the address", () => {
  it("writes the section and the plan view into ?tab=", async () => {
    await show();
    side("План");
    expect(params().get("tab")).toBe("month");
    plan("Платежи и доходы");
    expect(params().get("tab")).toBe("payments");
    side("Цели");
    expect(params().get("tab")).toBe("goals");
    expect(screen.getByRole("heading", { level: 1, name: "Цели" })).toBeInTheDocument();
  });
  it("opens the view named in the address and shows it after a reload", async () => {
    await show("/navigator?tab=dates");
    expect(open()).toEqual(["Даты"]);
    cleanup();
    await show(window.location.pathname + window.location.search);
    expect(open()).toEqual(["Даты"]);
  });
  it("goes back and forward between views with the browser buttons", async () => {
    await show();
    side("План");
    plan("Даты");
    plan("Прогноз и решения");
    expect(open()).toEqual(["Прогноз и решения"]);
    act(() => window.history.back());
    await waitFor(() => expect(open()).toEqual(["Даты"]));
    act(() => window.history.back());
    await waitFor(() => expect(open()).toEqual(["Месяц"]));
    act(() => window.history.forward());
    await waitFor(() => expect(open()).toEqual(["Даты"]));
    expect(params().get("tab")).toBe("dates");
  });
  it("keeps the dates layout in ?view= without adding history entries and drops it elsewhere", async () => {
    await show("/navigator?tab=dates");
    const length = window.history.length;
    const layout = within(await screen.findByRole("group", { name: "Вид дат" }));
    fireEvent.click(layout.getByRole("button", { name: "Лента" }));
    expect(params().get("view")).toBe("feed");
    fireEvent.click(layout.getByRole("button", { name: "Сетка" }));
    expect(params().get("view")).toBe("grid");
    expect(window.history.length).toBe(length);
    plan("Прогноз и решения");
    expect(params().has("view")).toBe(false);
  });
  it("opens the dates layout named in ?view=", async () => {
    await show("/navigator?tab=dates&view=feed");
    const layout = within(await screen.findByRole("group", { name: "Вид дат" }));
    expect(layout.getByRole("button", { name: "Лента" })).toHaveAttribute("aria-pressed", "true");
  });
  it("rewrites the old addresses to the current ones", async () => {
    await show("/navigator?tab=plan");
    await waitFor(() => expect(params().get("tab")).toBe("month"));
    expect(open()).toEqual(["Месяц"]);
    cleanup();
    await show("/navigator?tab=calendar");
    await waitFor(() => expect(params().get("tab")).toBe("dates"));
    expect(params().get("view")).toBe("grid");
    expect(open()).toEqual(["Даты"]);
  });
  it("falls back to the overview for an unknown tab", async () => {
    await show("/navigator?tab=nonsense");
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Разделы плана" })).toBeNull();
  });
});
