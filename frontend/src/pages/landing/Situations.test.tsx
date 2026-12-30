import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ru } from "@/shared/i18n/ru";
import { Situations } from "./Situations";

describe("Situations", () => {
  const t = ru.landingStory;

  it("shows the first situation with its steps and moves with the chips and the arrows", () => {
    render(<Situations />);
    expect(screen.getByRole("tab", { name: t.cases[0].tab }).getAttribute("aria-selected")).toBe(
      "true",
    );
    expect(screen.getByText(t.cases[0].steps[0])).toBeTruthy();

    fireEvent.click(screen.getByRole("tab", { name: t.cases[1].tab }));
    expect(screen.getByText(t.cases[1].steps[0])).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: t.casesNext }));
    expect(screen.getByText(t.cases[2].steps[0])).toBeTruthy();

    // from the last one the arrow goes round to the first
    fireEvent.click(screen.getByRole("button", { name: t.casesNext }));
    expect(screen.getByText(t.cases[0].steps[0])).toBeTruthy();
  });
});
