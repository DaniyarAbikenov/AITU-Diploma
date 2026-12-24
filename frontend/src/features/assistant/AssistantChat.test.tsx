// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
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

describe("the free question", () => {
  it("is offered only with a model, sends the text and shows the saved history with its sources", async () => {
    const chat = vi.spyOn(api, "chat").mockResolvedValue({
      answer: "Это деньги на счетах без отложенного.",
      source: "model",
      tools: ["search_knowledge"],
      sources: ["Откуда это число: Можно тратить в день"],
      asOf: "2026-12-24",
    });
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
    client.setQueryData(q.assistant.queryKey, { questions: [], model: true });
    client.setQueryData(q.chatHistory.queryKey, {
      items: [
        {
          id: 1,
          role: "user",
          text: "Что такое свободные деньги?",
          source: null,
          tools: [],
          sources: [],
          createdAt: "",
        },
        {
          id: 2,
          role: "assistant",
          text: "Деньги без платежей.",
          source: "model",
          tools: ["search_knowledge"],
          sources: ["Откуда это число: Можно тратить в день"],
          createdAt: "",
        },
      ],
    });
    render(
      <QueryClientProvider client={client}>
        <AssistantChat />
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Спросить" }));
    expect(screen.getByText("Деньги без платежей.")).toBeInTheDocument();
    expect(
      screen.getByText("Источник: Откуда это число: Можно тратить в день"),
    ).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Спросите про свои деньги или про расчёты"), {
      target: { value: "  А если без накоплений?  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Отправить" }));
    await waitFor(() => expect(chat).toHaveBeenCalledWith("А если без накоплений?"));
  });

  it("is not offered without a model", () => {
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
    client.setQueryData(q.assistant.queryKey, { questions: [], model: false });
    render(
      <QueryClientProvider client={client}>
        <AssistantChat />
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Спросить" }));
    expect(screen.queryByRole("button", { name: "Отправить" })).toBeNull();
  });
});
