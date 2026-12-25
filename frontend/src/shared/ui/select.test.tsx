import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { Select } from "./select";
import { choose, optionTexts } from "@/test/choose";

const Fruits = (props: Partial<Parameters<typeof Select>[0]>) => (
  <form aria-label="Форма">
    <label>
      Фрукт
      <Select name="fruit" {...props}>
        <option value="">Не выбран</option>
        <option value="a">Абрикос</option>
        <option value="b" disabled>
          Банан
        </option>
        <option value="c">Вишня</option>
      </Select>
    </label>
  </form>
);

const form = () => new FormData(screen.getByRole("form") as HTMLFormElement);

describe("Select", () => {
  it("is found by its label, shows the default and puts the value into the form", () => {
    render(<Fruits defaultValue="c" />);
    const box = screen.getByLabelText("Фрукт");
    expect(box).toHaveAttribute("role", "combobox");
    expect(box).toHaveTextContent("Вишня");
    expect(form().get("fruit")).toBe("c");
  });

  it("opens a list of its own, picks by a click and closes", () => {
    const onChange = vi.fn();
    render(<Fruits onChange={onChange} />);
    const box = screen.getByLabelText("Фрукт");
    expect(optionTexts(box)).toEqual(["Не выбран", "Абрикос", "Банан", "Вишня"]);
    choose(box, "Абрикос");
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ target: { value: "a", name: "fruit" } }),
    );
    expect(box).toHaveTextContent("Абрикос");
    expect(box).toHaveAttribute("aria-expanded", "false");
    expect(form().get("fruit")).toBe("a");
  });

  it("does not pick a disabled option", () => {
    render(<Fruits />);
    const box = screen.getByLabelText("Фрукт");
    fireEvent.click(box);
    const banana = screen.getByRole("option", { name: "Банан" });
    expect(banana).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(banana);
    expect(form().get("fruit")).toBe("");
  });

  it("works from the keyboard: arrows skip disabled options, Enter picks, letters jump", () => {
    render(<Fruits defaultValue="a" />);
    const box = screen.getByLabelText("Фрукт");
    fireEvent.keyDown(box, { key: "ArrowDown" });
    const list = screen.getByRole("listbox");
    fireEvent.keyDown(list, { key: "ArrowDown" }); // over the disabled «Банан»
    fireEvent.keyDown(list, { key: "Enter" });
    expect(box).toHaveTextContent("Вишня");
    fireEvent.keyDown(box, { key: "а" });
    expect(box).toHaveTextContent("Абрикос");
  });

  it("follows a controlled value", () => {
    const { rerender } = render(<Fruits value="a" />);
    const box = screen.getByLabelText("Фрукт");
    choose(box, "c");
    expect(box).toHaveTextContent("Абрикос"); // the owner did not change the value
    rerender(<Fruits value="c" />);
    expect(box).toHaveTextContent("Вишня");
    expect(box).toHaveAttribute("value", "c");
  });

  it("blocks the form while a required list is empty", () => {
    render(<Fruits required defaultValue="" />);
    const proxy = document.querySelector<HTMLInputElement>('input[name="fruit"]')!;
    expect(proxy.validity.valid).toBe(false);
    choose(screen.getByRole("combobox"), "a");
    expect(proxy.validity.valid).toBe(true);
  });
});

it("keeps the click on an option from reaching the label, which would open the list again", () => {
  render(<Fruits />);
  fireEvent.click(screen.getByLabelText("Фрукт"));
  expect(fireEvent.click(screen.getByRole("option", { name: "Вишня" }))).toBe(false);
});

it("opens as a sheet at the bottom on a phone and still picks", () => {
  const real = window.matchMedia;
  window.matchMedia = ((q: string) => ({ ...real(q), matches: true })) as typeof real;
  try {
    const onChange = vi.fn();
    render(<Fruits onChange={onChange} />);
    fireEvent.click(screen.getByLabelText("Фрукт"));
    expect(document.querySelector(".ui-select-sheet")).not.toBeNull();
    fireEvent.click(screen.getByRole("option", { name: "Вишня" }));
    expect(onChange).toHaveBeenCalled();
    expect(form().get("fruit")).toBe("c");
  } finally {
    window.matchMedia = real;
  }
});
