// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { McpPanel } from "@/features/profile";
import { api } from "@/shared/api/client";

const tokens = {
  items: [
    {
      id: 1,
      name: "Claude Code",
      prefix: "mcp_Hk3d",
      scopes: ["get_reserve"],
      createdAt: "2026-12-01T00:00:00Z",
      expiresAt: "2027-03-22T00:00:00Z",
      lastUsedAt: null,
    },
  ],
  scopes: [
    { id: "get_reserve", title: "Запас" },
    { id: "search_knowledge", title: "Объяснения" },
  ],
  days: [30, 90, 365],
  max: 5,
};

const show = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <McpPanel />
    </QueryClientProvider>,
  );

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("McpPanel", () => {
  it("shows nothing when the server does not offer it", async () => {
    vi.spyOn(api, "mcpTokens").mockRejectedValue(new Error("403"));
    vi.spyOn(api, "mcpCalls").mockRejectedValue(new Error("403"));
    const { container } = show();
    await waitFor(() => expect(api.mcpTokens).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("lists the accesses, makes one with only what was ticked and shows the token once", async () => {
    vi.spyOn(api, "mcpTokens").mockResolvedValue(tokens);
    vi.spyOn(api, "mcpCalls").mockResolvedValue({ items: [] });
    const create = vi.spyOn(api, "createMcpToken").mockResolvedValue({
      ...tokens.items[0],
      id: 2,
      name: "Ноутбук",
      scopes: ["get_reserve", "search_knowledge"],
      token: "mcp_secret-token",
    });
    show();
    expect(await screen.findByText(/mcp_Hk3d/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Новый доступ" }));
    const submit = screen.getByRole("button", { name: "Разрешить и создать доступ" });
    expect(submit).toBeDisabled(); // no name yet
    fireEvent.change(screen.getByLabelText("Название"), { target: { value: "Ноутбук" } });
    // only the general texts are ticked in advance: nothing about the person
    const reserve = screen.getByLabelText(/На сколько дней хватит накоплений/);
    expect(reserve).not.toBeChecked();
    fireEvent.click(reserve);
    fireEvent.click(submit);
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith({
        name: "Ноутбук",
        scopes: ["search_knowledge", "get_reserve"],
        expiresInDays: 90,
      }),
    );
    expect(await screen.findByText("mcp_secret-token")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Готово" }));
    expect(screen.queryByText("mcp_secret-token")).toBeNull();
  });
});
