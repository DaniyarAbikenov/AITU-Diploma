// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import { Compare } from "./Compare";

vi.mock("@/shared/ui/charts", () => ({ CompareChart: () => null }));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const point = { date: "2027-01-31", p10: 0, p25: 0, p50: 0, p75: 0, p90: 0 };
const variant = (endBalance: number) => ({
  result: {
    firstNegative: null,
    minBalance: 1,
    minDate: "2027-01-04",
    endBalance,
    pShortfall: 0,
    score: 50,
    runwayMonths: 1,
    dti: 0,
  },
  points: [point],
  loans: [],
});

describe("comparing two variants", () => {
  it("asks the server once the figures are there and shows both columns", async () => {
    vi.spyOn(api, "loans").mockResolvedValue({ items: [] } as never);
    const compare = vi.spyOn(api, "compare").mockResolvedValue({
      as_of: "2026-12-16",
      model_version: "m",
      until: "2027-01-31",
      variants: [variant(100), variant(80), variant(130)],
    });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <Compare today="2026-12-16" incomes={[]} />
      </QueryClientProvider>,
    );
    expect(screen.getByText(/два варианта появятся/)).toBeInTheDocument();
    expect(compare).not.toHaveBeenCalled();
    fireEvent.change(await screen.findByLabelText("Сколько долларов"), {
      target: { value: "1000" },
    });
    expect(await screen.findByText(/зависит от курса/, {}, { timeout: 3000 })).toBeInTheDocument();
    const [until, variants] = compare.mock.calls[0];
    expect(until).toBe("2027-01-31");
    // exchanged at once, then later at a lower and a higher rate than today's
    const [now, low, high] = variants.map((v) => v[0].rate);
    expect(now).toBeNull();
    expect(low!).toBeLessThan(high!);
  });
});
