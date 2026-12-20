import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DateInput, MonthInput } from "./date-input";

// 12 December 2026, midday in Almaty
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-12T07:00:00Z"));
});
afterEach(() => vi.useRealTimers());

function Form({
  onSubmit,
  children,
}: {
  onSubmit: (v: Record<string, FormDataEntryValue>) => void;
  children: React.ReactNode;
}) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit(Object.fromEntries(new FormData(e.currentTarget)));
      }}
    >
      {children}
      <button>Сохранить</button>
    </form>
  );
}

const type = (box: HTMLElement, value: string) => fireEvent.change(box, { target: { value } });
const openCalendar = () =>
  fireEvent.click(screen.getByRole("button", { name: "Выбрать в календаре" }));

describe("DateInput", () => {
  it("shows the default day-first and submits ISO", () => {
    let got: Record<string, FormDataEntryValue> = {};
    render(
      <Form onSubmit={(v) => (got = v)}>
        <label>
          Дата
          <DateInput name="date" required defaultValue="2026-12-05" />
        </label>
      </Form>,
    );
    const box = screen.getByLabelText(/Дата/, { selector: "input" });
    expect(box).toHaveValue("05.12.2026");
    fireEvent.click(screen.getByText("Сохранить"));
    expect(got.date).toBe("2026-12-05");
  });

  it("puts the dots in while digits are typed", () => {
    let got: Record<string, FormDataEntryValue> = {};
    render(
      <Form onSubmit={(v) => (got = v)}>
        <DateInput aria-label="Дата" name="date" />
      </Form>,
    );
    const box = screen.getByLabelText("Дата");
    type(box, "0103");
    expect(box).toHaveValue("01.03");
    type(box, "01032026");
    expect(box).toHaveValue("01.03.2026");
    fireEvent.click(screen.getByText("Сохранить"));
    expect(got.date).toBe("2026-03-01");
  });

  it("tidies free-form text on leaving the field", () => {
    render(<DateInput aria-label="Дата" />);
    const box = screen.getByLabelText("Дата");
    type(box, "1.3.26");
    fireEvent.blur(box);
    expect(box).toHaveValue("01.03.2026");
  });

  it("blocks a date that does not exist or is out of bounds", () => {
    let sent = 0;
    render(
      <Form onSubmit={() => sent++}>
        <DateInput aria-label="Дата" name="date" max="2026-12-12" />
      </Form>,
    );
    const box = screen.getByLabelText("Дата") as HTMLInputElement;
    type(box, "31.02.2026");
    fireEvent.click(screen.getByText("Сохранить"));
    expect(sent).toBe(0);
    expect(box.validationMessage).toBe("Введите дату как дд.мм.гггг");
    type(box, "13.12.2026");
    expect(box.validationMessage).toBe("Не позже 12.12.2026");
    type(box, "12.12.2026");
    expect(box).toBeValid();
  });

  it("picks a day in the calendar, with today marked and days past max switched off", () => {
    const changes: string[] = [];
    render(<DateInput aria-label="Дата" max="2026-12-12" onValueChange={(v) => changes.push(v)} />);
    openCalendar();
    const panel = screen.getByRole("group", { name: "Календарь" });
    expect(
      within(panel).getByRole("button", { name: "декабрь 2026. Выбрать месяц и год" }),
    ).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "12 декабря 2026" })).toHaveAttribute(
      "aria-current",
      "date",
    );
    expect(within(panel).getByRole("button", { name: "13 декабря 2026" })).toBeDisabled();
    expect(within(panel).getByRole("button", { name: "Следующий месяц" })).toBeDisabled();
    // the calendar opens on today and focuses it, so the keyboard works at once
    expect(document.activeElement).toHaveAccessibleName("12 декабря 2026");
    fireEvent.click(within(panel).getByRole("button", { name: "3 декабря 2026" }));
    expect(screen.getByLabelText("Дата")).toHaveValue("03.12.2026");
    expect(changes).toEqual(["2026-12-03"]);
    expect(screen.queryByRole("group", { name: "Календарь" })).toBeNull();
  });

  it("jumps to another month and year through the title", () => {
    render(<DateInput aria-label="Дата" defaultValue="2026-12-05" />);
    openCalendar();
    fireEvent.click(screen.getByRole("button", { name: /Выбрать месяц и год/ }));
    fireEvent.click(screen.getByRole("button", { name: /Выбрать год/ }));
    fireEvent.click(screen.getByRole("button", { name: "2019" }));
    fireEvent.click(screen.getByRole("button", { name: "март 2019" }));
    fireEvent.click(screen.getByRole("button", { name: "8 марта 2019" }));
    expect(screen.getByLabelText("Дата")).toHaveValue("08.03.2019");
  });

  it("moves through days with the arrow keys", () => {
    render(<DateInput aria-label="Дата" defaultValue="2026-12-31" />);
    openCalendar();
    const day = screen.getByRole("button", { name: "31 декабря 2026" });
    expect(day).toHaveFocus();
    fireEvent.keyDown(day, { key: "ArrowRight" });
    expect(screen.getByRole("button", { name: "1 января 2027" })).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: "ArrowUp" });
    expect(screen.getByRole("button", { name: "25 декабря 2026" })).toHaveFocus();
  });

  it("offers quick picks that fit the field", () => {
    const past = render(<DateInput aria-label="Дата" max="2026-12-12" />);
    openCalendar();
    fireEvent.click(screen.getByRole("button", { name: "Вчера" }));
    expect(screen.getByLabelText("Дата")).toHaveValue("11.12.2026");
    past.unmount();

    render(<DateInput aria-label="Срок" />);
    openCalendar();
    expect(screen.queryByRole("button", { name: "Вчера" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Через месяц" }));
    expect(screen.getByLabelText("Срок")).toHaveValue("12.01.2027");
  });

  it("clears an optional field but offers no clearing for a required one", () => {
    const { rerender } = render(<DateInput aria-label="Дата" defaultValue="2026-12-05" />);
    openCalendar();
    fireEvent.click(screen.getByRole("button", { name: "Очистить" }));
    expect(screen.getByLabelText("Дата")).toHaveValue("");
    rerender(<DateInput aria-label="Дата" defaultValue="2026-12-05" required key="r" />);
    openCalendar();
    expect(screen.queryByRole("button", { name: "Очистить" })).toBeNull();
  });

  it("closes on Escape without letting the key reach a dialog around it", () => {
    const outer = vi.fn();
    document.addEventListener("keydown", outer);
    render(<DateInput aria-label="Дата" />);
    openCalendar();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("group", { name: "Календарь" })).toBeNull();
    expect(outer).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Дата")).toHaveFocus();
    document.removeEventListener("keydown", outer);
  });

  it("works controlled and follows a value set from outside", () => {
    function Controlled() {
      const [v, setV] = useState("2026-12-01");
      return (
        <>
          <DateInput aria-label="Дата" value={v} onValueChange={setV} />
          <output>{v}</output>
          <button onClick={() => setV("2026-11-30")}>Сброс</button>
        </>
      );
    }
    const { container } = render(<Controlled />);
    const box = screen.getByLabelText("Дата");
    type(box, "05.12.2026");
    expect(container.querySelector("output")?.textContent).toBe("2026-12-05");
    type(box, "05.12.20"); // half-typed: not 2020, the value is simply not there yet
    expect(container.querySelector("output")?.textContent).toBe("");
    fireEvent.click(screen.getByText("Сброс"));
    expect(box).toHaveValue("30.11.2026");
  });
});

describe("MonthInput", () => {
  it("types and picks a month and submits YYYY-MM", () => {
    let got: Record<string, FormDataEntryValue> = {};
    render(
      <Form onSubmit={(v) => (got = v)}>
        <MonthInput aria-label="Срок" name="deadline" required min="2026-12" />
      </Form>,
    );
    const box = screen.getByLabelText("Срок");
    openCalendar();
    expect(screen.getByRole("button", { name: "ноябрь 2026" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Предыдущий год" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Выбрать в календаре" }));
    type(box, "032027");
    expect(box).toHaveValue("03.2027");
    openCalendar();
    expect(screen.getByRole("button", { name: "март 2027" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    fireEvent.click(screen.getByRole("button", { name: "июнь 2027" }));
    expect(box).toHaveValue("06.2027");
    fireEvent.click(screen.getByText("Сохранить"));
    expect(got.deadline).toBe("2027-06");
  });
});
