// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, q } from "@/shared/api/client";
import { ShockScenarios } from "./ShockScenarios";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const point = (p50: number) => ({ date: "2027-01-01", p10: 0, p25: 0, p50, p75: 0, p90: 0 });
const preset = (id: string) => ({
  id,
  name: id,
  description: "",
  shocks: [{ type: "fx" as const, value: 20 }],
});

function setup(probabilistic: boolean) {
  const client = new QueryClient();
  client.setQueryData(q.scenarioPresets.queryKey, [preset("fx20"), preset("inf5"), preset("job3")]);
  client.setQueryData(q.resilience.queryKey, { probabilistic } as never);
  const run = vi.spyOn(api, "scenarioRun").mockResolvedValue({
    as_of: "",
    model_version: "",
    base: [point(500_000), point(300_000)],
    scenario: [point(500_000), point(100_000)],
    deltas: [
      { label: "", base: "", scenario: "", status: "ok" },
      { label: "", base: "", scenario: "", status: "ok" },
      { label: "", base: "", scenario: "", status: "ok" },
      { label: "", base: "5%", scenario: "40%", status: "risk" },
    ],
  });
  render(
    <QueryClientProvider client={client}>
      <ShockScenarios />
    </QueryClientProvider>,
  );
  return run;
}

describe("ShockScenarios", () => {
  it("shows the lowest balance and the chance of a gap for a picked shock", async () => {
    const run = setup(true);
    fireEvent.click(await screen.findByRole("button", { name: "Доллар +20%" }));
    expect(await screen.findByText(/Риск уйти в минус: сейчас 5%, в сценарии 40%/)).toBeTruthy();
    expect(screen.getByText(/Самый низкий остаток/)).toBeTruthy();
    expect(run).toHaveBeenCalledTimes(1);
  });

  it("hides the chance while the history is too short for it", async () => {
    setup(false);
    fireEvent.click(await screen.findByRole("button", { name: "Три месяца без дохода" }));
    expect(await screen.findByText(/Самый низкий остаток/)).toBeTruthy();
    expect(screen.queryByText(/Риск уйти в минус:/)).toBeNull();
  });
});
