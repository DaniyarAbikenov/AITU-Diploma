import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";
import { beforeEach } from "vitest";

// findBy/waitFor wait up to 1 s by default: too little for screens that load several queries on a busy CI runner
configure({ asyncUtilTimeout: 5000 });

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
