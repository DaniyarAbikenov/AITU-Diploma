import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { hereAddress, useFocusTarget, useReturn } from "@/shared/routing/url-state";

afterEach(() => cleanup());
const search = () => new URLSearchParams(window.location.search);

function FocusProbe({ late = false }: { late?: boolean }) {
  useFocusTarget();
  return (
    <details>
      <summary>Ещё</summary>
      {!late && <section id="nv-needs">Ежедневные потребности</section>}
    </details>
  );
}

describe("?focus=: the block a button leads to", () => {
  it("scrolls to the block, opens what folds it and drops the parameter", () => {
    window.history.replaceState(null, "", "/navigator?tab=payments&focus=needs");
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    render(<FocusProbe />);
    const block = screen.getByText("Ежедневные потребности");
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(block.closest("details")?.open).toBe(true);
    expect(block.classList.contains("nv-focused")).toBe(true);
    expect(document.activeElement).toBe(block);
    expect(search().get("focus")).toBeNull();
    expect(search().get("tab")).toBe("payments");
  });

  it("waits for a block that appears after the data loads", async () => {
    window.history.replaceState(null, "", "/navigator?tab=payments&focus=needs");
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    const { rerender } = render(<FocusProbe late />);
    expect(scroll).not.toHaveBeenCalled();
    rerender(<FocusProbe />);
    await act(async () => {}); // the observer reports the new block
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it("a row that never appears lands on the list it belongs to", async () => {
    vi.useFakeTimers();
    window.history.replaceState(null, "", "/navigator?tab=payments&focus=obligation-99");
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    function Rows() {
      useFocusTarget();
      return <section id="nv-obligations">Платежи</section>;
    }
    render(<Rows />);
    expect(scroll).not.toHaveBeenCalled();
    await act(async () => {
      vi.advanceTimersByTime(3000);
    });
    expect(scroll).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Платежи").classList.contains("nv-focused")).toBe(true);
    vi.useRealTimers();
  });

  it("drops a block that is not known", () => {
    window.history.replaceState(null, "", "/navigator?tab=payments&focus=%3Cx%3E");
    render(<FocusProbe />);
    expect(search().get("focus")).toBeNull();
  });
});

function ReturnProbe() {
  const way = useReturn();
  return way.back ? <button onClick={way.goBack}>{way.backTab}</button> : <p>некуда</p>;
}

describe("?back=: a flow returns to the screen it was started from", () => {
  it("the import opened from the overview returns to the overview block", () => {
    window.history.replaceState(null, "", "/navigator?tab=home&mode=live");
    const back = hereAddress("home-operations");
    expect(back).toBe("/navigator?tab=home&mode=live&focus=home-operations");
    window.history.pushState(
      null,
      "",
      `/navigator?tab=transactions&mode=live&back=${encodeURIComponent(back)}`,
    );
    const seen = vi.fn();
    window.addEventListener("popstate", seen);
    render(<ReturnProbe />);
    fireEvent.click(screen.getByRole("button", { name: "home" }));
    expect(window.location.pathname + window.location.search).toBe(back);
    expect(seen).toHaveBeenCalled(); // the open view follows the address
    window.removeEventListener("popstate", seen);
  });

  it("never leaves the app", () => {
    window.history.replaceState(null, "", "/navigator?tab=transactions&back=%2F%2Fevil.example");
    render(<ReturnProbe />);
    expect(screen.getByText("некуда")).toBeTruthy();
  });
});
