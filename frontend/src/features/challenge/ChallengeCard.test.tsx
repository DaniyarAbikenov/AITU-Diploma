// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { Challenge } from "@/shared/api/types";
import { ChallengeCard } from "./ChallengeCard";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const show = (data: Challenge) => {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(q.challenge.queryKey, data);
  client.setQueryData(q.pushKey.queryKey, { key: null });
  render(
    <QueryClientProvider client={client}>
      <ChallengeCard />
    </QueryClientProvider>,
  );
};

describe("the weekly challenge", () => {
  it("offers a category with its limit and starts it on a press", () => {
    const start = vi.spyOn(api, "startChallenge").mockResolvedValue({ current: null, choices: [] });
    show({
      current: null,
      choices: [{ category: "food", name: "Продукты", usual: 20_000, suggested: 16_000 }],
    });
    fireEvent.click(screen.getByRole("button", { name: "Начать" }));
    return vi.waitFor(() => expect(start).toHaveBeenCalledWith("food", 16_000));
  });
  it("says what a finished week saved", () => {
    show({
      current: {
        category: "food",
        name: "Продукты",
        limit: 16_000,
        spent: 12_000,
        usual: 20_000,
        startsOn: "2026-12-08",
        endsOn: "2026-12-14",
        daysLeft: 0,
        finished: true,
        known: true,
        saved: 8_000,
        reserveDays: 2,
      },
      choices: [],
    });
    expect(screen.getByText(/Сэкономили 8\s000\s₸, \+2 дня к запасу/)).toBeInTheDocument();
  });
});
