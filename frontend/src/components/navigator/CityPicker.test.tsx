import { useState } from "react";
import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { CityPicker } from "./CityPicker";

function Harness({ start = "Алматы" }: { start?: string }) {
  const [city, setCity] = useState(start);
  return (
    <form>
      <CityPicker value={city} onChange={setCity} name="city" />
    </form>
  );
}

const box = () => screen.getByRole("combobox") as HTMLInputElement;
const chosen = () => (document.querySelector('input[name="city"]') as HTMLInputElement).value;

describe("CityPicker", () => {
  it("keeps the big cities as buttons and picks one", () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Астана" }));
    expect(chosen()).toBe("Астана");
    expect(screen.getByRole("button", { name: "Астана" })).toHaveAttribute("aria-pressed", "true");
  });

  it("filters while typing and picks with the mouse", () => {
    render(<Harness />);
    fireEvent.change(box(), { target: { value: "кокш" } });
    const opts = screen.getAllByRole("option");
    expect(opts).toHaveLength(1);
    expect(opts[0]).toHaveTextContent("Кокшетау");
    expect(opts[0]).toHaveTextContent("Акмолинская область");
    fireEvent.click(opts[0]);
    expect(chosen()).toBe("Кокшетау");
    expect(box().value).toBe("");
    expect(screen.getByText(/Выбран:/)).toHaveTextContent("Кокшетау, Акмолинская область");
  });

  it("works from the keyboard: arrows move, Enter picks, Escape closes", () => {
    render(<Harness />);
    fireEvent.change(box(), { target: { value: "тау" } });
    const first = screen.getAllByRole("option")[0];
    expect(box()).toHaveAttribute("aria-activedescendant", first.id);
    fireEvent.keyDown(box(), { key: "ArrowDown" });
    const second = screen.getAllByRole("option")[1];
    expect(second).toHaveAttribute("aria-selected", "true");
    expect(box()).toHaveAttribute("aria-activedescendant", second.id);
    fireEvent.keyDown(box(), { key: "ArrowUp" });
    fireEvent.keyDown(box(), { key: "ArrowUp" });
    expect(screen.getAllByRole("option").at(-1)).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(chosen()).not.toBe("Алматы");
    expect(screen.queryAllByRole("option")).toHaveLength(0);

    fireEvent.change(box(), { target: { value: "ал" } });
    expect(screen.getAllByRole("option").length).toBeGreaterThan(0);
    fireEvent.keyDown(box(), { key: "Escape" });
    expect(screen.queryAllByRole("option")).toHaveLength(0);
    expect(box().value).toBe("");
  });

  it("searches in Latin and Kazakh", () => {
    render(<Harness />);
    fireEvent.change(box(), { target: { value: "qostanay" } });
    expect(screen.getByRole("option")).toHaveTextContent("Костанай");
    fireEvent.change(box(), { target: { value: "Өскемен" } });
    expect(screen.getByRole("option")).toHaveTextContent("Усть-Каменогорск");
  });

  it("says so when nothing is found, and does not change the city", () => {
    render(<Harness />);
    fireEvent.change(box(), { target: { value: "Нью-Йорк" } });
    expect(screen.queryAllByRole("option")).toHaveLength(0);
    expect(screen.getByRole("status")).toHaveTextContent("Такого города нет в списке");
    fireEvent.keyDown(box(), { key: "Enter" });
    expect(chosen()).toBe("Алматы");
  });

  it("opens the whole list on ArrowDown from an empty box", () => {
    render(<Harness />);
    box().focus();
    fireEvent.keyDown(box(), { key: "ArrowDown" });
    expect(screen.getAllByRole("option")).toHaveLength(89);
  });

  it("shows a stored city that is not in the list as it is", () => {
    render(<Harness start="Бишкек" />);
    expect(screen.getByText(/Выбран:/)).toHaveTextContent("Бишкек");
    expect(chosen()).toBe("Бишкек");
  });
});
