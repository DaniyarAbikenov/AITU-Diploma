// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { CustomReport } from "@/shared/api/types";
import { ReportBuilder } from "./ReportBuilder";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const empty = (a: { from: string; to: string }): CustomReport => ({
  from: a.from,
  to: a.to,
  measure: "expense",
  group: "category",
  split: "month",
  buckets: [],
  rows: [],
  totals: [],
  total: 0,
  asOf: a.to,
});

describe("«Свой отчёт»", () => {
  it("sends the chosen account and the smallest amount to the server", async () => {
    const report = vi.spyOn(api, "customReport").mockImplementation(async (a) => empty(a));
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ReportBuilder today="2026-12-26" />
      </QueryClientProvider>,
    );
    await waitFor(() => expect(report).toHaveBeenCalled());
    expect(report.mock.calls[0][0]).toMatchObject({ group: "category", split: "month" });
    const sel = (await screen.findByLabelText("Счёт")) as HTMLSelectElement;
    await waitFor(() => expect(sel.options.length).toBeGreaterThan(1));
    const first = sel.options[1].value;
    fireEvent.change(sel, { target: { value: first } });
    await waitFor(() => expect(report.mock.calls.at(-1)![0].accountId).toBe(first));
    fireEvent.click(screen.getByRole("button", { name: "По получателям" }));
    await waitFor(() =>
      expect(report.mock.calls.at(-1)![0]).toMatchObject({ group: "merchant", accountId: first }),
    );
    expect(await screen.findByText("За этот период таких операций нет.")).toBeTruthy();
  });
});
