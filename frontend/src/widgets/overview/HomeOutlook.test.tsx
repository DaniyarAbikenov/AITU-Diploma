// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

const state: { radar?: unknown; dti?: unknown } = {};
vi.mock("@tanstack/react-query", () => ({
  useQuery: (o: { queryKey: string[] }) => ({
    data: o.queryKey[0] === "radar" ? state.radar : state.dti,
  }),
}));
vi.mock("@/shared/api/client", () => ({
  q: { radar: { queryKey: ["radar"] }, dti: { queryKey: ["dti"] } },
}));

import { HomeOutlook } from "./HomeOutlook";

afterEach(cleanup);

describe("the outlook next to the limit", () => {
  it("names the date of the gap, its chance, the debt load and opens «Что если»", () => {
    state.radar = { ready: true, gap: { date: "2026-01-12", about: 15_000, level: "small" } };
    state.dti = [{ month: "2026-12", dti: 0.38, level: "warn" }];
    const go = vi.fn();
    render(<HomeOutlook go={go} chance={23} />);
    expect(
      screen.getByText(/Деньги закончатся 12 янв, не хватит около 15\s000\s₸/),
    ).toBeInTheDocument();
    expect(screen.getByText("Шанс уйти в минус за 90 дней: 23%")).toBeInTheDocument();
    expect(screen.getByText("Платежи по долгам: 38% дохода")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Что если…" }));
    expect(go).toHaveBeenCalledWith("forecast", { focus: "ideas" });
  });
  it("draws no line without its figure", () => {
    state.radar = undefined;
    state.dti = [];
    render(<HomeOutlook go={vi.fn()} chance={null} />);
    expect(screen.queryByText(/Деньги закончатся/)).toBeNull();
    expect(screen.queryByText(/Шанс/)).toBeNull();
    expect(screen.queryByText(/Платежи по долгам/)).toBeNull();
    expect(screen.getByRole("button", { name: "Что если…" })).toBeInTheDocument();
  });
});
