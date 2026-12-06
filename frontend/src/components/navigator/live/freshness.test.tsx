import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Preliminary } from "./common";
import { FreshnessContext } from "./freshness";

describe("Preliminary badge", () => {
  it("is hidden while the data is fresh", () => {
    const { container } = render(
      <FreshnessContext.Provider value={{ stale: false, through: "2026-12-05" }}>
        <Preliminary />
      </FreshnessContext.Provider>,
    );
    expect(container).toBeEmptyDOMElement();
  });
  it("shows the date the data is known up to when stale", () => {
    render(
      <FreshnessContext.Provider value={{ stale: true, through: "2026-12-03" }}>
        <Preliminary />
      </FreshnessContext.Provider>,
    );
    expect(screen.getByText(/предварительно · данные до 3 декабря/)).toBeInTheDocument();
  });
  it("shows a plain badge when freshness is unknown", () => {
    render(<Preliminary />);
    expect(screen.getByText("предварительно")).toBeInTheDocument();
  });
});
