import { useEffect, useState } from "react";

/** Follows a CSS media query. The server and the first paint assume it does not match, then the browser says. */
export function useMediaQuery(query: string): boolean {
  // the answer is known at once in the browser: starting from «no» draws a phone as a desktop for one frame
  const [on, setOn] = useState(
    () =>
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia(query).matches,
  );
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const m = window.matchMedia(query);
    const sync = () => setOn(m.matches);
    sync();
    m.addEventListener("change", sync);
    return () => m.removeEventListener("change", sync);
  }, [query]);
  return on;
}
