import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { MoneyInput } from "./money-input";

function Form({ onSubmit }: { onSubmit: (v: FormDataEntryValue | null) => void }) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit(new FormData(e.currentTarget).get("amount"));
      }}
    >
      <label>
        Сумма
        <MoneyInput name="amount" min={1} required defaultValue={1500} />
      </label>
      <button>Сохранить</button>
    </form>
  );
}

const type = (box: HTMLElement, value: string, caret?: number) =>
  fireEvent.change(box, {
    target: {
      value,
      ...(caret === undefined ? {} : { selectionStart: caret, selectionEnd: caret }),
    },
  });

describe("MoneyInput", () => {
  it("shows the default grouped and submits the plain number", () => {
    let got: FormDataEntryValue | null = null;
    render(<Form onSubmit={(v) => (got = v)} />);
    const box = screen.getByLabelText("Сумма");
    expect(box).toHaveValue("1 500");
    type(box, "3000000");
    expect(box).toHaveValue("3 000 000");
    fireEvent.click(screen.getByText("Сохранить"));
    expect(got).toBe("3000000");
  });

  it("keeps the caret where the digit was typed", () => {
    render(<Form onSubmit={() => undefined} />);
    const box = screen.getByLabelText("Сумма") as HTMLInputElement;
    box.focus();
    type(box, "1 9234", 3); // a 9 typed after the 1
    expect(box).toHaveValue("19 234");
    expect(box.selectionStart).toBe(2);
    type(box, "1 234", 1); // that 9 deleted
    expect(box).toHaveValue("1 234");
    expect(box.selectionStart).toBe(1);
  });

  it("does not accept letters and blocks a value below the minimum", () => {
    let sent = 0;
    render(<Form onSubmit={() => sent++} />);
    const box = screen.getByLabelText("Сумма");
    type(box, "ab0");
    expect(box).toHaveValue("0");
    fireEvent.click(screen.getByText("Сохранить"));
    expect(sent).toBe(0);
    expect(box).toBeInvalid();
  });

  it("works controlled and reports the plain string", () => {
    function Controlled() {
      const [v, setV] = useState("");
      return (
        <>
          <MoneyInput aria-label="Сумма" value={v} onValueChange={setV} step="any" />
          <output>{v}</output>
        </>
      );
    }
    const { container } = render(<Controlled />);
    type(screen.getByLabelText("Сумма"), "1 234 567,8");
    expect(screen.getByLabelText("Сумма")).toHaveValue("1 234 567,8");
    expect(container.querySelector("output")?.textContent).toBe("1234567.8");
  });
});
