import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import { Navigator } from "@/app/navigator/Navigator";
import { signIn } from "@/shared/lib/auth";
import type { Features } from "@/shared/api/types";
import { ALL_OPEN, featureView } from "./features";
import { open, resetLiveCrudBeforeEach } from "@/test/live-crud";

vi.mock("@/shared/ui/charts", () => ({
  Chart: () => <div>График</div>,
  FanChart: () => <div>График</div>,
  Sparkline: () => <div>Спарклайн</div>,
  baseAxis: () => ({}),
}));
const serve = (f: Partial<Features>) =>
  vi.spyOn(api, "features").mockResolvedValue({ on: {}, overview: "smart", ...f });

describe("featureView", () => {
  it("opens everything but the hidden strategy while the server has said nothing", () => {
    expect(ALL_OPEN.open("home") && ALL_OPEN.open("payments") && ALL_OPEN.on("assistant")).toBe(
      true,
    );
    expect(ALL_OPEN.on("spend_strategy")).toBe(false);
    expect(ALL_OPEN.staticOverview).toBe(false);
  });
  it("closes every view of a section, never the profile, and lands on the first open one", () => {
    const v = featureView(
      { on: { "section.home": false, "section.plan": false }, overview: "static" },
      true,
    );
    for (const tab of ["home", "month", "dates", "payments", "forecast"] as const)
      expect(v.open(tab)).toBe(false);
    expect(v.open("profile") && v.open("more")).toBe(true);
    expect(v.first).toBe("transactions");
    expect(v.staticOverview).toBe(true);
  });
});

describe("the navigator with switches", () => {
  resetLiveCrudBeforeEach();
  beforeEach(() => window.history.replaceState(null, "", "/navigator"));

  it("drops a closed section from the menus and from the overview", async () => {
    serve({ on: { "section.goals": false, assistant: false } });
    await open();
    await screen.findByText("Последние операции");
    expect(screen.queryByRole("button", { name: "Цели" })).toBeNull();
    expect(screen.queryByText("Спросить")).toBeNull();
  });
  it("sends an old link of a closed section to the first open one", async () => {
    serve({ on: { "section.home": false } });
    window.history.replaceState(null, "", "/navigator?tab=home");
    await open();
    await waitFor(() => expect(window.location.search).toContain("tab=month"));
  });
  it("keeps the site working when the switches cannot be read", async () => {
    vi.spyOn(api, "features").mockRejectedValue(new Error("нет связи"));
    await signIn("mock@example.com");
    render(
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <Navigator />
      </QueryClientProvider>,
    );
    expect(
      await screen.findByText("Последние операции", {}, { timeout: 5000 }),
    ).toBeInTheDocument();
  });
  it("shows no block of the situation on the static overview", async () => {
    const cards = vi.spyOn(api, "smartInsights");
    const banner = vi.spyOn(api, "storyBanner");
    serve({ overview: "static" });
    await open();
    await screen.findByText("Последние операции");
    expect(cards).not.toHaveBeenCalled();
    expect(banner).not.toHaveBeenCalled();
  });
});
