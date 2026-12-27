// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { McpConsent } from "@/pages/mcp-consent";
import { api } from "@/shared/api/client";

vi.mock("@/shared/lib/auth", async (orig) => ({
  ...(await orig<typeof import("@/shared/lib/auth")>()),
  useSession: () => ({ user: { id: "1" }, onboarded: true }),
}));

const tokens = {
  items: [],
  scopes: [
    { id: "get_spending_limit", title: "Лимит" },
    { id: "search_knowledge", title: "Объяснения" },
    { id: "get_operations", title: "Операции" },
    { id: "get_operations_with_merchants", title: "Операции с продавцами" },
  ],
  days: [30, 90, 365],
  max: 5,
};
const assign = vi.fn();

const show = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <McpConsent />
    </QueryClientProvider>,
  );

beforeEach(() => {
  window.history.pushState(
    {},
    "",
    "/oauth/mcp?client_id=mcpc_1&redirect_uri=https%3A%2F%2Fclaude.ai%2Fcb&state=s1&code_challenge=abc&code_challenge_method=S256",
  );
  Object.defineProperty(window, "location", {
    configurable: true,
    value: { ...window.location, assign, search: window.location.search, pathname: "/oauth/mcp" },
  });
  vi.spyOn(api, "mcpTokens").mockResolvedValue(tokens);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  assign.mockReset();
});

describe("McpConsent", () => {
  it("names the client, leaves operations unticked and sends only what was ticked", async () => {
    vi.spyOn(api, "mcpOauthClient").mockResolvedValue({
      name: "Claude",
      redirectHost: "claude.ai",
    });
    const approve = vi
      .spyOn(api, "mcpOauthApprove")
      .mockResolvedValue({ redirectTo: "https://claude.ai/cb?code=x&state=s1" });
    show();
    expect(await screen.findByText(/Claude просит доступ/)).toBeTruthy();
    expect(screen.getByText(/claude\.ai после ответа/)).toBeTruthy();
    const ops = screen.getByLabelText(/^Операции: дата/) as HTMLInputElement;
    expect(ops.checked).toBe(false);
    fireEvent.click(ops);
    fireEvent.click(screen.getByRole("button", { name: "Разрешить" }));
    await waitFor(() =>
      expect(assign).toHaveBeenCalledWith("https://claude.ai/cb?code=x&state=s1"),
    );
    expect(approve).toHaveBeenCalledWith({
      clientId: "mcpc_1",
      redirectUri: "https://claude.ai/cb",
      state: "s1",
      codeChallenge: "abc",
      codeChallengeMethod: "S256",
      scopes: [
        "get_spending_limit",
        "get_shortfall_risk",
        "get_month_spending",
        "search_knowledge",
        "get_operations",
      ],
      expiresInDays: 90,
    });
  });

  it("declining sends the person back with a refusal and shares nothing", async () => {
    vi.spyOn(api, "mcpOauthClient").mockResolvedValue({
      name: "Claude",
      redirectHost: "claude.ai",
    });
    const approve = vi.spyOn(api, "mcpOauthApprove");
    vi.spyOn(api, "mcpOauthDeny").mockResolvedValue({
      redirectTo: "https://claude.ai/cb?error=access_denied&state=s1",
    });
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Отклонить" }));
    await waitFor(() =>
      expect(assign).toHaveBeenCalledWith("https://claude.ai/cb?error=access_denied&state=s1"),
    );
    expect(approve).not.toHaveBeenCalled();
  });

  it("an unknown client or address shows an error and offers nothing to allow", async () => {
    vi.spyOn(api, "mcpOauthClient").mockRejectedValue(new Error("400"));
    show();
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Разрешить" })).toBeNull();
  });
});
