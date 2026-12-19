import { useCallback, useEffect, useState } from "react";

/**
 * When a row leaves a list the user is scrolled to the bottom of, the page gets shorter and the browser pulls the
 * scroll position up by the row's height: the screen jumps. `hold` keeps the height of the leaving element as empty
 * space below the list, so nothing moves; the space is let go as soon as the person scrolls by themselves.
 */
export function useHoldSpace() {
  const [space, setSpace] = useState(0);
  const hold = useCallback((el: Element | null | undefined) => {
    const height = el?.getBoundingClientRect().height ?? 0;
    if (height > 0) setSpace((s) => s + Math.ceil(height));
  }, []);
  useEffect(() => {
    if (!space) return;
    const release = () => setSpace(0);
    const keys = (e: KeyboardEvent) => {
      if (["PageUp", "PageDown", "ArrowUp", "ArrowDown", "Home", "End", " "].includes(e.key))
        release();
    };
    window.addEventListener("wheel", release, { passive: true });
    window.addEventListener("touchmove", release, { passive: true });
    window.addEventListener("keydown", keys);
    return () => {
      window.removeEventListener("wheel", release);
      window.removeEventListener("touchmove", release);
      window.removeEventListener("keydown", keys);
    };
  }, [space]);
  return { hold, style: space ? { paddingBottom: space } : undefined };
}

/** What leaves the list when a row is dealt with: the row, or its whole group when it was the last one in it. */
export function leaving(row: Element | null | undefined): Element | null {
  if (!row) return null;
  const group = row.closest(".nv-review-group");
  return group && group.querySelectorAll(".nav-live-row").length === 1 ? group : row;
}
