// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { AssistantChat } from "./AssistantChat";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("the assistant's chips", () => {
  it("asks the pressed question and shows the answer of the server", async () => {
    const ask = vi.spyOn(api, "ask").mockResolvedValue({
      question: "limit",
      answer: "Можно тратить до 5 000 ₸ в день.",
      source: "template",
      asOf: "2026-12-16",
    });
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
    client.setQueryData(q.assistant.queryKey, {
      questions: [{ id: "limit", text: "Сколько можно тратить сегодня?" }],
      model: false,
    });
    render(
      <QueryClientProvider client={client}>
        <AssistantChat />
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Спросить" }));
    fireEvent.click(screen.getByRole("button", { name: "Сколько можно тратить сегодня?" }));
    expect(await screen.findByText("Можно тратить до 5 000 ₸ в день.")).toBeInTheDocument();
    expect(ask).toHaveBeenCalledWith("limit");
    expect(screen.queryByText("Пересказала локальная модель")).toBeNull();
  });
});
