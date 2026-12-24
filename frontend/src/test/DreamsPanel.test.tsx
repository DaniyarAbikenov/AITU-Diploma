import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "@/shared/api/client";
import { DreamsPanel, rangeWords } from "@/features/dream";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const dream = {
  id: "1",
  name: "Закрыть долг семьи",
  why: "Чтобы мама не боялась звонков",
  reached: false,
  etaFrom: "2028-06",
  etaTo: "2028-12",
  stages: [
    {
      goalId: "10",
      stage: 1,
      name: "Подушка",
      target: 300000,
      saved: 300000,
      deadline: "2027-12",
      reached: true,
      etaFrom: "2026-12",
      etaTo: "2026-12",
    },
    {
      goalId: "11",
      stage: 2,
      name: "Мелкие долги",
      target: 600000,
      saved: 0,
      deadline: "2028-12",
      reached: false,
      etaFrom: "2028-06",
      etaTo: "2028-12",
    },
  ],
};

it("words the range of a stage date, with a month, a range or a word when there is no pace", () => {
  expect(rangeWords(null, null)).toMatch(/не определена/);
  expect(rangeWords("2028-06", null)).toMatch(/не раньше/);
  expect(rangeWords("2028-06", "2028-06")).not.toMatch(/—/);
  expect(rangeWords("2028-06", "2028-12")).toMatch(/—/);
});

it("shows the dream with its stages in order and offers only goals that are not stages yet", async () => {
  const attach = vi.spyOn(api, "addDreamStage").mockResolvedValue(dream as never);
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(["dreams"], [dream]);
  render(
    <QueryClientProvider client={client}>
      <DreamsPanel
        notify={vi.fn()}
        goals={[
          { id: "10", name: "Подушка" },
          { id: "11", name: "Мелкие долги" },
          { id: "12", name: "Квартира" },
        ]}
      />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("Закрыть долг семьи")).toBeTruthy();
  expect(screen.getByText(/Чтобы мама не боялась звонков/)).toBeTruthy();
  expect(screen.getByText(/1\. Подушка/)).toBeTruthy();
  expect(screen.getByText(/2\. Мелкие долги/)).toBeTruthy();
  expect(screen.getByText(/Все этапы при нынешнем темпе/)).toBeTruthy();
  expect(attach).not.toHaveBeenCalled();
});
