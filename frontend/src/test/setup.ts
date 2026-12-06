import "@testing-library/jest-dom/vitest";
import { beforeEach } from "vitest";

// the open view is kept in the address, so every test starts from a clean one
beforeEach(() => window.history.replaceState(null, "", "/"));

Object.defineProperty(window, "scrollTo", {
  writable: true,
  value: () => {},
});

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => {},
  }),
});
