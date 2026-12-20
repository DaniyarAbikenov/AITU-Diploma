import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/shared/api/client";
import { RefreshButton } from "./RefreshButton";

describe("RefreshButton", () => {
  it("asks the server to forget and refetches what is on the screen", async () => {
    const refresh = vi.spyOn(api, "refresh").mockResolvedValue({ ok: true } as never);
    const client = new QueryClient();
    const invalidate = vi.spyOn(client, "invalidateQueries");
    render(
      <QueryClientProvider client={client}>
        <RefreshButton />
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Обновить данные" }));
    await waitFor(() => expect(invalidate).toHaveBeenCalled());
    expect(refresh).toHaveBeenCalledTimes(1);
  });
});
