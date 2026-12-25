import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PeriodInput } from "./PeriodInput";
import { periodProblem, presetPeriod } from "@/shared/lib/period";
import type { Period } from "@/shared/lib/period";

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-12T07:00:00Z"));
});
afterEach(() => vi.useRealTimers());

describe("presetPeriod", () => {
  it("fills the dates of each quick button", () => {
    expect(presetPeriod("thisMonth", "2026-12-12")).toEqual({
      from: "2026-12-01",
      to: "2026-12-31",
    });
    expect(presetPeriod("nextMonth", "2026-12-12")).toEqual({
      from: "2027-01-01",
      to: "2027-01-31",
    });
    expect(presetPeriod("days30", "2026-12-12")).toEqual({ from: "2026-12-12", to: "2027-01-11" });
    expect(presetPeriod("days90", "2026-12-12").to).toBe("2027-03-12");
  });
  it("looks back from today for a history", () => {
    expect(presetPeriod("thisMonth", "2026-12-12", true)).toEqual({
      from: "2026-12-01",
      to: "2026-12-12",
    });
    expect(presetPeriod("prevMonth", "2026-12-12", true)).toEqual({
      from: "2026-11-01",
      to: "2026-11-30",
    });
    expect(presetPeriod("last30", "2026-12-12", true)).toEqual({
      from: "2026-11-13",
      to: "2026-12-12",
    });
  });
  it("names what is wrong with a pair", () => {
    expect(periodProblem({ from: "2026-12-10", to: "2026-12-01" })).toBe("order");
    expect(periodProblem({ from: "", to: "2026-12-01" })).toBe("empty");
    expect(periodProblem({ from: "2026-01-01", to: "2026-12-01" }, 100)).toBe("long");
    expect(periodProblem({ from: "2026-12-01", to: "2026-12-31" }, 100)).toBe("");
  });
});

function Host({
  onChange,
  ...rest
}: { onChange: (p: Period) => void } & Partial<React.ComponentProps<typeof PeriodInput>>) {
  const [v, setV] = useState<Period>({ from: "2026-12-01", to: "2026-12-31" });
  return (
    <PeriodInput
      value={v}
      onChange={(p) => {
        setV(p);
        onChange(p);
      }}
      today="2026-12-12"
      {...rest}
    />
  );
}

describe("PeriodInput", () => {
  it("a quick button fills both dates", () => {
    const seen: Period[] = [];
    render(<Host onChange={(p) => seen.push(p)} />);
    fireEvent.click(screen.getByRole("button", { name: "30 дней" }));
    expect(seen.at(-1)).toEqual({ from: "2026-12-12", to: "2027-01-11" });
    expect((screen.getByLabelText("По") as HTMLInputElement).value).toBe("11.01.2027");
  });
  it("takes any typed pair and holds back an inverted one", () => {
    const seen: Period[] = [];
    render(<Host onChange={(p) => seen.push(p)} />);
    fireEvent.change(screen.getByLabelText("По"), { target: { value: "15.12.2026" } });
    expect(seen.at(-1)).toEqual({ from: "2026-12-01", to: "2026-12-15" });
    fireEvent.change(screen.getByLabelText("По"), { target: { value: "01.11.2026" } });
    expect(seen).toHaveLength(1);
    expect(screen.getByRole("alert").textContent).toContain("раньше начала");
  });
  it("offers back-looking buttons in past mode and nothing after today", () => {
    render(<Host onChange={() => {}} past max="2026-12-12" />);
    expect(screen.getByRole("button", { name: "Последние 30 дней" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Следующий месяц" })).toBeNull();
  });
  it("locks the start when it is fixed and keeps the quick buttons inside the bounds", () => {
    render(<Host onChange={() => {}} fixedFrom max="2027-02-01" />);
    expect((screen.getByLabelText("С") as HTMLInputElement).disabled).toBe(true);
    expect(screen.queryByRole("button", { name: "90 дней" })).toBeNull();
    expect(screen.getByRole("button", { name: "30 дней" })).toBeTruthy();
  });
});
