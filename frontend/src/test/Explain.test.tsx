import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { accounts } from "@/shared/api/mock";
import { signIn, signOut } from "@/shared/lib/auth";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

function storage() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    clear: () => values.clear(),
  };
}
async function show(url: string) {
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
const limitLink = () =>
  waitFor(() => {
    const link = screen
      .getAllByRole("link", { name: /Откуда это число/ })
      .find((a) => a.getAttribute("href")?.includes("n=safe_daily"));
    expect(link).toBeTruthy();
    return link!;
  });
const params = () => new URLSearchParams(window.location.search);

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("scrollTo", () => {});
  signOut();
  accounts.forEach((a) =>
    Object.assign(a, { kind: "current", confirmed: true, balanceKnown: true }),
  );
});

describe("the limit explains itself", () => {
  it("opens in a window over the screen and stays a link to the page of the number", async () => {
    await show("/navigator?mode=live");
    const link = await limitLink();
    expect(link.getAttribute("href")).toContain("tab=explain");
    expect(link.getAttribute("href")).toContain("n=safe_daily");
    fireEvent.click(link);
    const win = await screen.findByRole("dialog");
    expect(await within(win).findByText("Из чего сложилось")).toBeInTheDocument();
    expect(within(win).getByText("Как считается")).toBeInTheDocument();
    // the screen underneath stays where it was, and there is nothing to go «back» to
    expect(params().get("tab") ?? "home").toBe("home");
    expect(within(win).queryByRole("button", { name: "Назад" })).toBeNull();
  });

  it("opens straight from a pasted address", async () => {
    await show("/navigator?mode=live&tab=explain&n=safe_daily");
    expect(await screen.findByText("Текущие счета и наличные")).toBeInTheDocument();
    expect(screen.getByText(/Данные на .* · расчёт explain-1/)).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("модель mock");
  });

  it("shows a card with the formula inputs on focus", async () => {
    await show("/navigator?mode=live");
    fireEvent.focus(await limitLink());
    expect(
      await screen.findByText(/Сколько можно тратить каждый день/, {}, { timeout: 3000 }),
    ).toBeInTheDocument();
  });

  it("says plainly that a number is unknown to the page", async () => {
    await show("/navigator?mode=live&tab=explain&n=nothing");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});
