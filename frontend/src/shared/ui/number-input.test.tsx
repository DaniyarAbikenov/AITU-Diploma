import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { cleanNumber, NumberInput } from "./number-input";

describe("NumberInput", () => {
  it("keeps digits only and reads a comma as the decimal point", () => {
    expect(cleanNumber("12,5", true, false)).toBe("12.5");
    expect(cleanNumber("1.2.3", true, false)).toBe("1.23");
    expect(cleanNumber("12,5", false, false)).toBe("125");
    expect(cleanNumber("-4a", false, true)).toBe("-4");
    expect(cleanNumber("-4", false, false)).toBe("4");
  });

  it("is a text field with the number pad and checks min and max", () => {
    render(
      <label>
        День
        <NumberInput name="day" min={1} max={31} />
      </label>,
    );
    const box = screen.getByLabelText("День") as HTMLInputElement;
    expect(box).toHaveAttribute("type", "text");
    expect(box).toHaveAttribute("inputmode", "numeric");
    fireEvent.change(box, { target: { value: "4x0" } });
    expect(box).toHaveValue("40");
    expect(box.validity.valid).toBe(false);
    expect(box.validationMessage).toBe("Не больше 31");
    fireEvent.change(box, { target: { value: "15" } });
    expect(box.validity.valid).toBe(true);
  });
});
