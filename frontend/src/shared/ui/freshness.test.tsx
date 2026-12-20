import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FreshnessBadge } from "./common";
import { FreshnessContext } from "./freshness";

const badge = (value: { stale: boolean; through: string | null }, onUpdate = () => {}) =>
  render(
    <FreshnessContext.Provider value={value}>
      <FreshnessBadge onUpdate={onUpdate} />
    </FreshnessContext.Provider>,
  );

describe("freshness badge", () => {
  it("is hidden while the data is fresh", () => {
    const { container } = badge({ stale: false, through: "2026-12-05" });
    expect(container).toBeEmptyDOMElement();
  });
  it("shows the date the data is known up to when stale", () => {
    badge({ stale: true, through: "2026-12-03" });
    expect(screen.getByRole("button", { name: /данные до 3 декабря/ })).toBeInTheDocument();
  });
  it("shows a plain mark when freshness is unknown", () => {
    badge({ stale: true, through: null });
    expect(screen.getByRole("button", { name: "предварительно" })).toBeInTheDocument();
  });
  it("opens a window that leads to the balances", () => {
    const update = vi.fn();
    badge({ stale: true, through: "2026-12-03" }, update);
    fireEvent.click(screen.getByRole("button", { name: /данные до/ }));
    fireEvent.click(screen.getByRole("button", { name: "Обновить остатки" }));
    expect(update).toHaveBeenCalledOnce();
  });
});
