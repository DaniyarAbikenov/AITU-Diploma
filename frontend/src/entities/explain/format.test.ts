import { describe, expect, it } from "vitest";
import { amountText } from "./format";

describe("amountText", () => {
  it("shows a share as a percent", () => {
    expect(amountText(0.92, "percent")).toBe("92%");
    expect(amountText(null, "percent")).toBe("—");
  });
});
