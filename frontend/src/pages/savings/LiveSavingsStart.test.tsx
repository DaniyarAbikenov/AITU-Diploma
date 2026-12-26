// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import type { SavingsStart } from "@/shared/api/types";
import { LiveSavingsStart } from "./LiveSavingsStart";
import type { LiveProps } from "@/shared/model/types";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const data: SavingsStart = {
  potential: 38_000,
  months: 3,
  cutShare: 0.2,
  potentialLines: [],
  places: [
    {
      key: "kofiks",
      name: "Cofix",
      monthly: 21_600,
      visits: 14,
      average: 1_543,
      share: 0.3,
      keys: ["kofiks"],
      byMonth: [],
      target: null,
    },
  ],
  categories: [{ id: "cafe", name: "Кафе", monthly: 30_000, share: 0.4, target: null }],
  quickWins: [
    { key: "spotify", name: "Spotify", monthly: 2_900, decision: null, stillCharged: false },
  ],
  groups: [],
  coffeeSuggestion: null,
  uncoveredShare: 0.31,
  step: {
    id: "place:kofiks",
    kind: "place",
    ref: "kofiks",
    name: "Cofix",
    visits: 14,
    amount: 21_600,
    suggested: 17_300,
    xp: 3,
    index: 1,
    total: 3,
  },
  done: [],
  weekly: false,
};

function show(value: SavingsStart) {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(q.savingsStart.queryKey, value);
  const go = vi.fn();
  render(
    <QueryClientProvider client={client}>
      <LiveSavingsStart {...({ go, notify: vi.fn() } as unknown as LiveProps)} />
    </QueryClientProvider>,
  );
  return { go };
}

describe("«С чего начать экономить»", () => {
  it("offers a cheaper way for a subscription only when the register has one, with its page", () => {
    show({
      ...data,
      quickWins: [
        {
          key: "spotify",
          name: "Spotify",
          monthly: 2_900,
          decision: null,
          stillCharged: false,
          perk: {
            id: "spotify-student",
            service: "Spotify Premium",
            condition: "студент аккредитованного вуза",
            text: "Тариф для студентов.",
            url: "https://www.spotify.com/kz-ru/student/",
            pageIs: "страница Spotify для Казахстана",
            checkedOn: "2026-12-26",
          },
        },
        { key: "netflix", name: "Netflix", monthly: 4_000, decision: null, stillCharged: false },
      ],
    });
    expect(screen.getAllByText(/Можно дешевле/)).toHaveLength(1);
    expect(screen.getByText(/Для кого: студент аккредитованного вуза/)).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Открыть страницу сервиса" }).getAttribute("href"),
    ).toBe("https://www.spotify.com/kz-ru/student/");
  });

  it("shows one figure and one step, and puts a limit with the suggested sum", async () => {
    const target = vi.spyOn(api, "savingsTarget").mockResolvedValue({ xp: 3 });
    show(data);
    expect(screen.getByText(/38\s000\s₸/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Лимит: Cofix" })).toBeInTheDocument();
    expect(screen.getByText(/31% трат без названия места/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Поставить лимит" }));
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() => expect(target).toHaveBeenCalledWith("place", "kofiks", 17_300));
  });

  it("records what the person says about a subscription", async () => {
    const decide = vi.spyOn(api, "savingsSubscription").mockResolvedValue({ xp: 0 });
    show(data);
    fireEvent.click(screen.getByRole("button", { name: "Отменить" }));
    await waitFor(() => expect(decide).toHaveBeenCalledWith("spotify", "cancel"));
  });

  it("asks for a statement instead of a figure when there is too little data", () => {
    const { go } = show({
      ...data,
      potential: null,
      step: null,
      places: [],
      categories: [],
      quickWins: [],
    });
    expect(screen.queryByText("Можно сэкономить около")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Загрузить выписку" }));
    expect(go).toHaveBeenCalledWith("transactions", { import: "1" });
  });
});
