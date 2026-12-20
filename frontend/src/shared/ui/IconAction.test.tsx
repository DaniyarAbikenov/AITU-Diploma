import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Pencil } from "lucide-react";
import { IconAction } from "./IconAction";

// jsdom has no PointerEvent: give it the one property the component reads
class TouchLikeEvent extends MouseEvent {
  pointerType: string;
  constructor(type: string, init: MouseEventInit & { pointerType?: string } = {}) {
    super(type, init);
    this.pointerType = init.pointerType ?? "mouse";
  }
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("IconAction", () => {
  it("has an accessible name, no visible words and a tooltip tied to the button", () => {
    render(
      <IconAction
        icon={Pencil}
        label="Изменить"
        tip="Изменить банк и остаток"
        onClick={() => {}}
      />,
    );
    const b = screen.getByRole("button", { name: "Изменить" });
    expect(b).toHaveTextContent("");
    const tip = screen.getByRole("tooltip");
    expect(tip).toHaveTextContent("Изменить банк и остаток");
    expect(b.getAttribute("aria-describedby")).toBe(tip.id);
  });
  it("clicks normally", () => {
    const f = vi.fn();
    render(<IconAction icon={Pencil} label="Изменить" onClick={f} />);
    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));
    expect(f).toHaveBeenCalledOnce();
  });
  it("stays focusable when off and does not act", () => {
    const f = vi.fn();
    render(
      <IconAction icon={Pencil} label="Изменить" tip="Нужен тип счёта" disabled onClick={f} />,
    );
    const b = screen.getByRole("button", { name: "Изменить" });
    expect(b).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(b);
    expect(f).not.toHaveBeenCalled();
  });
  it("shows the hint on a long press without running the action, and hides it on Escape", () => {
    vi.useFakeTimers();
    vi.stubGlobal("PointerEvent", TouchLikeEvent);
    const f = vi.fn();
    const { container } = render(<IconAction icon={Pencil} label="Изменить" onClick={f} />);
    const b = screen.getByRole("button", { name: "Изменить" });
    const wrap = container.querySelector(".nav-icon-wrap")!;
    fireEvent.pointerDown(b, { pointerType: "touch" });
    act(() => {
      vi.advanceTimersByTime(500);
    });
    expect(wrap).toHaveClass("is-shown");
    fireEvent.pointerUp(b, { pointerType: "touch" });
    fireEvent.click(b); // the click that follows the release
    expect(f).not.toHaveBeenCalled();
    fireEvent.keyDown(b, { key: "Escape" });
    expect(wrap).not.toHaveClass("is-shown");
    // a short tap afterwards is a normal click
    fireEvent.pointerDown(b, { pointerType: "touch" });
    fireEvent.pointerUp(b, { pointerType: "touch" });
    fireEvent.click(b);
    expect(f).toHaveBeenCalledOnce();
  });
});
