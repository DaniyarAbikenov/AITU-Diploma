import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { signIn, signOut, startImpersonation } from "@/shared/lib/auth";
import * as shared from "@/shared/lib/shared-file";
import { db } from "@/shared/api/mock";

vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));
vi.mock("@/shared/lib/shared-file", async (original) => ({
  ...(await original<typeof import("@/shared/lib/shared-file")>()),
  takeSharedFile: vi.fn(),
  hasSharedFile: vi.fn(),
  clearSharedFile: vi.fn(),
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
const pdf = () => new File(["%PDF-1.4 synthetic"], "kaspi.pdf", { type: "application/pdf" });

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("scrollTo", () => {});
  signOut();
  vi.mocked(shared.takeSharedFile).mockReset().mockResolvedValue(null);
  vi.mocked(shared.hasSharedFile).mockReset().mockResolvedValue(false);
  vi.mocked(shared.clearSharedFile).mockReset().mockResolvedValue(undefined);
});

describe("a statement shared from another app (share_target)", () => {
  it("after sign-in opens «Операции» with the file in the usual preview; nothing is imported by itself", async () => {
    window.history.replaceState(null, "", "/navigator?mode=live");
    vi.mocked(shared.takeSharedFile).mockResolvedValue(pdf());
    await signIn("mock@example.com");
    show();
    expect(await screen.findByText("Проверьте перед загрузкой")).toBeInTheDocument();
    expect(new URLSearchParams(window.location.search).get("tab")).toBe("transactions");
    expect(screen.getByRole("button", { name: "Загрузить в выбранный счёт" })).toBeInTheDocument();
    expect(shared.takeSharedFile).toHaveBeenCalledTimes(1);
  });
  it("signed out: asks to sign in to load the statement and keeps the file", async () => {
    window.history.replaceState(null, "", "/navigator?tab=transactions&mode=live&shared=1");
    vi.mocked(shared.hasSharedFile).mockResolvedValue(true);
    show();
    expect(await screen.findByText("Войдите, чтобы загрузить выписку")).toBeInTheDocument();
    expect(shared.takeSharedFile).not.toHaveBeenCalled();
  });
  it("a file the worker refused: the import says why", async () => {
    window.history.replaceState(
      null,
      "",
      "/navigator?tab=transactions&mode=live&import=1&share_error=type",
    );
    await signIn("mock@example.com");
    show();
    expect(await screen.findByText(/Это не PDF/)).toBeInTheDocument();
    expect(new URLSearchParams(window.location.search).get("share_error")).toBeNull();
  });
  it("an administrator in someone else's account never sees it: the file is dropped", async () => {
    window.history.replaceState(null, "", "/navigator?mode=live");
    vi.mocked(shared.takeSharedFile).mockResolvedValue(pdf());
    await signIn("mock@example.com");
    startImpersonation({
      user: {
        id: "u2",
        email: "u@example.com",
        name: "Пользователь",
        city: "Алматы",
        currency: "KZT",
      },
      onboarded: true,
    });
    show();
    await screen
      .findByText("Пользователь", { selector: "[data-testid=nav-account-name]" })
      .catch(() => undefined);
    await vi.waitFor(() => expect(shared.clearSharedFile).toHaveBeenCalled());
    expect(shared.takeSharedFile).not.toHaveBeenCalled();
  });
  it("sign-out drops a file that is still waiting", async () => {
    await signIn("mock@example.com");
    vi.mocked(shared.clearSharedFile).mockClear();
    await signOut();
    expect(shared.clearSharedFile).toHaveBeenCalled();
  });
  it("waits while the first tour moves between views", async () => {
    window.history.replaceState(null, "", "/navigator?mode=live");
    vi.mocked(shared.takeSharedFile).mockResolvedValue(pdf());
    const before = db.me.tourDone;
    db.me.tourDone = false;
    try {
      await signIn("mock@example.com");
      show();
      await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
      expect(shared.takeSharedFile).not.toHaveBeenCalled();
    } finally {
      db.me.tourDone = before;
    }
  });
});
