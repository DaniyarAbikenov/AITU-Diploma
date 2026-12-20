import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { api } from "@/shared/api/client";
import { db } from "@/shared/api/mock";
import { signIn, signOut, startImpersonation } from "@/shared/lib/auth";
import { cardPosition } from "./Tour";
import { tourKey } from "./useTour";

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
const show = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const tour = () => screen.queryByText(/^Шаг \d из 6$/);
const me = db.me;

beforeEach(async () => {
  cleanup();
  vi.restoreAllMocks();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  signOut();
  db.me.tourDone = false;
  // the mock answers after a delay; here the record is written at once, so it cannot leak into the next test
  vi.spyOn(api, "updateMe").mockImplementation(async (p) => Object.assign(db.me, p));
  await signIn("mock@example.com");
});

describe("guided tour", () => {
  it("walks six steps, back and forth, and is recorded on the server", async () => {
    const save = vi.mocked(api.updateMe);
    show();
    expect(await screen.findByRole("dialog", { name: "Добавить операцию" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Назад" })).toBeNull();
    press("Далее");
    await waitFor(() => expect(window.location.search).toContain("tab=payments"));
    press("Назад");
    expect(screen.getByText("Шаг 1 из 6")).toBeInTheDocument();
    for (let i = 0; i < 5; i++) press("Далее");
    press("Готово");
    expect(tour()).toBeNull();
    expect(save).toHaveBeenCalledWith({ tourDone: true });
    expect(window.location.search).toContain("tab=home");
  });
  it("skip records it too, and a finished tour does not come back", async () => {
    const save = vi.mocked(api.updateMe);
    show();
    await screen.findByText("Шаг 1 из 6");
    press("Пропустить");
    expect(save).toHaveBeenCalledWith({ tourDone: true });
    expect(db.me.tourDone).toBe(true);
    cleanup();
    show();
    await screen.findByText(me.name, { selector: "[data-testid=nav-account-name]" });
    expect(tour()).toBeNull();
  });
  it("without a connection it stays closed and is sent again on the next visit", async () => {
    const save = vi.mocked(api.updateMe).mockRejectedValue(new TypeError("offline"));
    show();
    await screen.findByText("Шаг 1 из 6");
    press("Пропустить");
    expect(localStorage.getItem(tourKey(me.id))).toBe("1");
    cleanup();
    show();
    await waitFor(() => expect(save).toHaveBeenCalledTimes(2));
    expect(tour()).toBeNull();
  });
  it("can be replayed from the profile without writing again", async () => {
    db.me.tourDone = true;
    const save = vi.mocked(api.updateMe);
    window.history.replaceState(null, "", "/navigator?tab=profile");
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Показать тур ещё раз" }));
    expect(screen.getByText("Шаг 1 из 6")).toBeInTheDocument();
    press("Пропустить");
    expect(save).not.toHaveBeenCalled();
  });
  it("does not open for an administrator working in the account", async () => {
    startImpersonation({ user: { ...me }, onboarded: true });
    show();
    await screen.findByText(me.name, { selector: "[data-testid=nav-account-name]" });
    expect(tour()).toBeNull();
  });
});

describe("card position on a 375px phone", () => {
  const view = { width: 375, height: 667 };
  const card = { width: 340, height: 200 };
  it.each([
    ["no element", null],
    ["top right", { top: 60, left: 320, width: 44, height: 44 }],
    ["bottom", { top: 600, left: 0, width: 90, height: 56 }],
    ["a low element on a phone", { top: 700, left: 12, width: 350, height: 40 }],
    ["not scrolled to yet", { top: 1500, left: 12, width: 350, height: 100 }],
    ["taller than the window", { top: -100, left: 12, width: 350, height: 900 }],
  ])("stays inside the window: %s", (_, box) => {
    const p = cardPosition(box, card, view);
    expect(p.left).toBeGreaterThanOrEqual(12);
    expect(p.left + card.width).toBeLessThanOrEqual(view.width - 12);
    expect(p.top).toBeGreaterThanOrEqual(12);
    expect(p.top + card.height).toBeLessThanOrEqual(view.height - 12);
  });
});
