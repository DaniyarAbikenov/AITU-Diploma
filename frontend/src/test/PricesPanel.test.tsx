import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "@/shared/api/client";
import { PricesPanel } from "@/features/prices";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const rows = [
  {
    item: "Молоко 2,5%",
    unit: "л",
    official: 500,
    officialAsOf: "2026-11-01",
    people: 520,
    peopleCount: 4,
    mine: 540,
  },
  {
    item: "Яйца",
    unit: "10 шт",
    official: null,
    officialAsOf: null,
    people: null,
    peopleCount: 2,
    mine: null,
  },
  {
    item: "Рис",
    unit: "кг",
    official: 900,
    officialAsOf: "2026-11-01",
    people: null,
    peopleCount: 0,
    mine: null,
  },
];

it("shows official, people's and own prices; a figure from too few people is a word, no store is asked", async () => {
  vi.spyOn(api, "prices").mockResolvedValue({ city: "Алматы", minPeople: 3, rows } as never);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PricesPanel />
    </QueryClientProvider>,
  );
  expect(await screen.findByText(/\(4 чел\.\)/)).toBeTruthy();
  expect(screen.getByText(/недостаточно данных/)).toBeTruthy();
  expect(screen.getByText(/Магазин не нужен/)).toBeTruthy();
  expect(screen.queryByText(/магазин:/i)).toBeNull();
});
