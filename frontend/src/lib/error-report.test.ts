import { afterEach, describe as suite, expect, it, vi } from "vitest";
import { describe, frames, reportError } from "./error-report";

const chrome = `TypeError: Cannot read person@example.com 123456
    at render (https://nav.example/assets/index-a1.js:1:200)
    at https://nav.example/assets/vendor.js?v=person@example.com:3:4`;
const safari = `render@https://nav.example/assets/index-a1.js:1:200`;

suite("error report", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("keeps code positions and drops the message and the query", () => {
    expect(frames(chrome)).toEqual([
      { function: "?", filename: "/assets/vendor.js", lineno: 3, colno: 4 },
      { function: "render", filename: "/assets/index-a1.js", lineno: 1, colno: 200 },
    ]);
    expect(frames(safari)[0].function).toBe("render");
    const error = Object.assign(new TypeError("person@example.com 123456"), { stack: chrome });
    const report = JSON.stringify(describe(error, "/goals/42"));
    expect(report).not.toMatch(/example\.com|123456|42/);
    expect(describe("text with 5000", "/").name).toBe("NonError");
  });

  it("sends nothing outside production", () => {
    const send = vi.fn();
    vi.stubGlobal("fetch", send);
    reportError(new Error("x"));
    expect(send).not.toHaveBeenCalled();
  });
});
