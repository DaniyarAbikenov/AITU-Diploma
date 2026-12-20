import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigator } from "@/app/navigator/Navigator";
import { Avatar } from "@/features/profile/ProfileGeneral";
import { signIn, signOut } from "@/shared/lib/auth";
import { db } from "@/shared/api/mock";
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
async function open(address: string) {
  window.history.replaceState(null, "", address);
  await signIn("mock@example.com");
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <Navigator />
    </QueryClientProvider>,
  );
  await screen.findByText("Айгерим", { selector: "[data-testid=nav-account-name]" });
}
const page = () => document.body.textContent ?? "";

beforeEach(() => {
  cleanup();
  vi.stubGlobal("localStorage", storage());
  vi.stubGlobal("sessionStorage", storage());
  vi.stubGlobal("scrollTo", () => {});
  signOut();
});

describe("profile and shell without the extra captions", () => {
  it("has no footer caption, no «preliminary» line, no photo and no observer access", async () => {
    await open("/navigator?tab=profile&mode=live");
    expect(await screen.findByLabelText(/Телефон/)).toHaveAttribute(
      "placeholder",
      "+7 700 123 45 67",
    );
    for (const gone of [
      "Валюта KZT",
      "расчёты предварительные",
      "Необязательно, например",
      "Фото профиля",
    ])
      expect(page()).not.toContain(gone);
    cleanup();
    await open("/navigator?tab=profile&section=security&mode=live");
    expect(await screen.findByRole("heading", { name: /Пароль|Безопасность/ })).toBeTruthy();
    expect(page()).not.toContain("Доступ наблюдателям");
  });

  it("shows initials even when a photo was uploaded before", () => {
    const me = { ...db.me, avatar: "data:image/png;base64,AAAA" };
    const { container } = render(<Avatar me={me} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container).toHaveTextContent(me.name[0].toUpperCase());
  });
});
