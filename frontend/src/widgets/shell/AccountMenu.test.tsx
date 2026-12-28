import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const session = vi.hoisted(() => ({ value: undefined as unknown }));
vi.mock("@/shared/lib/auth", () => ({
  useSession: () => session.value,
  signOut: vi.fn(),
}));
vi.mock("@tanstack/react-query", async (orig) => ({
  ...(await orig<object>()),
  useQueryClient: () => ({ clear: vi.fn() }),
}));
vi.mock("@tanstack/react-router", () => ({
  Link: ({
    children,
    to,
    className,
  }: {
    children: React.ReactNode;
    to: string;
    className?: string;
  }) => (
    <a href={to} className={className}>
      {children}
    </a>
  ),
}));
import { AccountMenu } from "./AccountMenu";

describe("AccountMenu", () => {
  it("holds the place while the session is unknown, with no «Войти»", () => {
    session.value = undefined;
    const { container } = render(<AccountMenu signedOut={<a>Войти</a>} />);
    expect(screen.queryByText("Войти")).toBeNull();
    expect(container.querySelector(".pub-account-hold")).not.toBeNull();
  });
  it("shows «Войти» when signed out", () => {
    session.value = null;
    render(<AccountMenu signedOut={<a>Войти</a>} />);
    expect(screen.getByText("Войти")).toBeTruthy();
    expect(screen.queryByText("Открыть приложение")).toBeNull();
  });
  it("shows the avatar and the way into the app when signed in", () => {
    session.value = { user: { name: "Айгерим", email: "a@x.kz" }, onboarded: true };
    render(<AccountMenu signedOut={<a>Войти</a>} />);
    expect(screen.queryByText("Войти")).toBeNull();
    expect(screen.getByText("Открыть приложение").closest("a")?.getAttribute("href")).toBe(
      "/navigator",
    );
    expect(screen.getByText("А")).toBeTruthy();
  });
});
