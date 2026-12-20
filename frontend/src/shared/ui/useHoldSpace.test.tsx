import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { leaving, useHoldSpace } from "./useHoldSpace";

const box = (h: number) => ({ getBoundingClientRect: () => ({ height: h }) }) as unknown as Element;

describe("useHoldSpace", () => {
  it("keeps the height of the leaving row as space and lets it go when the person scrolls", () => {
    const { result } = renderHook(() => useHoldSpace());
    expect(result.current.style).toBeUndefined();
    act(() => result.current.hold(box(210.4)));
    act(() => result.current.hold(box(100)));
    expect(result.current.style).toEqual({ paddingBottom: 211 + 100 });
    act(() => {
      window.dispatchEvent(new Event("wheel"));
    });
    expect(result.current.style).toBeUndefined();
  });

  it("ignores a missing element", () => {
    const { result } = renderHook(() => useHoldSpace());
    act(() => result.current.hold(null));
    expect(result.current.style).toBeUndefined();
  });

  it("takes the whole group when the row is the last one in it", () => {
    document.body.innerHTML = `<details class="nv-review-group"><div class="nav-live-row" id="a"></div></details>
      <details class="nv-review-group"><div class="nav-live-row" id="b"></div><div class="nav-live-row" id="c"></div></details>`;
    expect(leaving(document.getElementById("a"))?.tagName).toBe("DETAILS");
    expect(leaving(document.getElementById("b"))?.id).toBe("b");
  });
});
