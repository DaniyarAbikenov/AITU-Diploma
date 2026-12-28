import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GoalsScreen } from "./GoalsScreen";

const goal = { id: "1", name: "Ноутбук", saved: 10, target: 100, lines: ["a", "b"] };

describe("GoalsScreen", () => {
  it("shows the extra block of a goal outside the folded details", () => {
    render(
      <GoalsScreen
        summary=""
        actions={null}
        empty={null}
        goals={[{ ...goal, extra: <p>Акции магазинов</p> }]}
      />,
    );
    const extra = screen.getByText("Акции магазинов");
    expect(extra.closest("details")).toBeNull();
  });

  it("shows nothing extra when a goal has none", () => {
    render(<GoalsScreen summary="" actions={null} empty={null} goals={[goal]} />);
    expect(screen.queryByText("Акции магазинов")).toBeNull();
  });
});
