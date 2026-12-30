import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { signIn, signOut } from "@/shared/lib/auth";
vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));

function show() {
  return render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
}
function storage() {
  const values = new Map<string, string>();
  return {
    getItem: (k: string) => values.get(k) ?? null,
    setItem: (k: string, v: string) => void values.set(k, v),
    removeItem: (k: string) => void values.delete(k),
    clear: () => values.clear(),
  };
}
const params = () => new URLSearchParams(window.location.search);

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("scrollTo", () => {});
  signOut();
});

describe("shortcuts of the installed app (manifest.webmanifest)", () => {
  it("«Добавить операцию» opens the new operation once and drops ?add= from the address", async () => {
    window.history.replaceState(null, "", "/navigator?tab=transactions&add=1&mode=live");
    await signIn("mock@example.com");
    show();
    expect(await screen.findByRole("heading", { name: "Новая операция" })).toBeInTheDocument();
    expect(params().get("add")).toBeNull();
    expect(params().get("tab")).toBe("transactions");
    // a reload of the same address does not open it again
    cleanup();
    show();
    await screen.findByRole("button", { name: /^Категории/ });
    expect(screen.queryByRole("heading", { name: "Новая операция" })).toBeNull();
  });
  it("«Загрузить выписку» opens the import and drops ?import= from the address", async () => {
    window.history.replaceState(null, "", "/navigator?tab=transactions&import=1&mode=live");
    await signIn("mock@example.com");
    show();
    expect(await screen.findByRole("heading", { name: "Загрузить выписку" })).toBeInTheDocument();
    expect(params().get("import")).toBeNull();
  });
  it("without a session the action is not done: the sign-in screen shows instead", async () => {
    window.history.replaceState(null, "", "/navigator?tab=transactions&add=1&mode=live");
    show();
    expect(await screen.findByText("Войдите, чтобы увидеть свои данные")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Новая операция" })).toBeNull();
  });
  it("the phone's «+» offers both: the statement opens the import, by hand the new operation", async () => {
    window.history.replaceState(null, "", "/navigator?tab=home&mode=live");
    await signIn("mock@example.com");
    show();
    const bar = () => within(screen.getByRole("navigation", { name: "Мобильная навигация" }));
    fireEvent.click(await bar().findByRole("button", { name: "Добавить" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /Загрузить выписку/ }));
    expect(await screen.findByRole("heading", { name: "Загрузить выписку" })).toBeInTheDocument();
    expect(params().get("tab")).toBe("transactions");
    // once more from the start: the other way of the same menu
    cleanup();
    show();
    await screen.findByRole("button", { name: /^Категории/ });
    fireEvent.click(bar().getByRole("button", { name: "Добавить" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /Добавить вручную/ }));
    expect(await screen.findByRole("heading", { name: "Новая операция" })).toBeInTheDocument();
  });
  it("«Ещё» leads to the settings of the profile and signs out", async () => {
    window.history.replaceState(null, "", "/navigator?tab=more&mode=live");
    await signIn("mock@example.com");
    show();
    await waitFor(() => expect(document.querySelector(".nav-more-screen")).not.toBeNull());
    const page = () => within(document.querySelector<HTMLElement>(".nav-more-screen")!);
    expect(page().getByRole("button", { name: "Выйти" })).toBeInTheDocument();
    expect(page().getByText(/mock@example.com/)).toBeInTheDocument();
    fireEvent.click(page().getByRole("button", { name: "Финансы" }));
    expect(params().get("tab")).toBe("profile");
    expect(params().get("section")).toBe("finance");
  });
  it("without a session there is no bottom bar", async () => {
    window.history.replaceState(null, "", "/navigator?mode=live");
    show();
    await screen.findByText("Войдите, чтобы увидеть свои данные");
    expect(screen.queryByRole("navigation", { name: "Мобильная навигация" })).toBeNull();
  });
});
