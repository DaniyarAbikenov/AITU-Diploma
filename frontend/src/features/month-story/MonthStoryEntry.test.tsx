// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { ru } from "@/shared/i18n/ru";
import { MonthStoryBanner, MonthStoryButton } from "./MonthStoryEntry";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const wrap = (client: QueryClient, ui: React.ReactElement) =>
  render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
const fresh = () =>
  new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });

describe("where the story is offered", () => {
  it("shows no plaque while the server offers no month", () => {
    const client = fresh();
    client.setQueryData(q.storyBanner.queryKey, { period: null });
    wrap(client, <MonthStoryBanner go={vi.fn()} />);
    expect(screen.queryByRole("button", { name: ru.story.open })).toBeNull();
  });

  it("offers the month on the plaque and opens it only on a press", async () => {
    const client = fresh();
    client.setQueryData(q.storyBanner.queryKey, { period: "2026-09" });
    client.setQueryData(q.monthStory("2026-09").queryKey, {
      period: "2026-09",
      eligible: true,
      coverage: 1,
      cards: (["month", "category", "biggest"] as const).map((key) => ({
        key,
        title: `Карточка ${key}`,
        value: 1,
        unit: "₸",
        text: "Текст",
        extra: {},
      })),
    });
    const seen = vi.spyOn(api, "storySeen").mockResolvedValue({ ok: true });
    wrap(client, <MonthStoryBanner go={vi.fn()} />);
    expect(screen.getByText("Итоги сентября готовы")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: ru.story.open }));
    expect(screen.getByRole("dialog")).toBeTruthy();
    await vi.waitFor(() => expect(seen).toHaveBeenCalledWith("2026-09", false));
  });

  it("the button of the operations does not fail when there is nothing to show", () => {
    const client = fresh();
    client.setQueryData(q.monthStory("2026-09").queryKey, {
      period: "2026-09",
      eligible: false,
      reason: "few_operations",
      coverage: 0.5,
      cards: [],
    });
    const seen = vi.spyOn(api, "storySeen").mockResolvedValue({ ok: true });
    wrap(client, <MonthStoryButton month={null} today="2026-10-20" go={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: ru.story.button }));
    expect(screen.getByText(ru.story.unavailable)).toBeTruthy();
    expect(seen).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: ru.story.close }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
