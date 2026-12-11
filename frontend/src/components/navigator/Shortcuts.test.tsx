import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "./Navigator";
import { signIn, signOut } from "@/lib/auth";
vi.mock("@/components/charts", () => ({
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
    expect(await screen.findByRole("heading", { name: "Импорт выписки" })).toBeInTheDocument();
    expect(params().get("import")).toBeNull();
  });
  it("without a session the action is not done: the sign-in screen shows instead", async () => {
    window.history.replaceState(null, "", "/navigator?tab=transactions&add=1&mode=live");
    show();
    expect(await screen.findByText("Войдите, чтобы увидеть свои данные")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Новая операция" })).toBeNull();
  });
});
