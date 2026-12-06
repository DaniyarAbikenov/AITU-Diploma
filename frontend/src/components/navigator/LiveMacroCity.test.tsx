import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { User } from "@/api/types";
import { LiveMacro } from "./live/LiveMacro";
import type { LiveProps } from "./live/types";

vi.mock("@/components/charts", () => ({
  Chart: () => null,
  Sparkline: () => null,
  baseAxis: () => ({}),
}));

const me = (city: string) =>
  ({ id: "u1", email: "a@b.kz", name: "Тест", city, currency: "KZT" }) as User;

function show(city: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <LiveMacro {...({ me: me(city) } as LiveProps)} />
    </QueryClientProvider>,
  );
}

describe("city prices on the macro screen", () => {
  it("lists prices of a city that has them", async () => {
    show("Алматы");
    expect(await screen.findByText("Цены в городе Алматы")).toBeInTheDocument();
    expect(await screen.findByText(/Хлеб пшеничный/)).toBeInTheDocument();
  });

  it("says there are no prices for a city without data, and shows no error", async () => {
    show("Кокшетау");
    expect(await screen.findByText(/Для города Кокшетау цен пока нет/)).toBeInTheDocument();
    expect(screen.queryByText(/Хлеб пшеничный/)).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
