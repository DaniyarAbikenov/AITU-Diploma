import { describe, expect, it } from "vitest";
import { DEFAULT_PICKED, pickedCurrencies, togglePicked } from "./rate-widget";

describe("rate widget pick", () => {
  it("starts with the dollar and keeps the user's pick, even an empty one", () => {
    expect(pickedCurrencies(null)).toEqual(DEFAULT_PICKED);
    expect(pickedCurrencies('["EUR","RUB"]')).toEqual(["EUR", "RUB"]);
    expect(pickedCurrencies("[]")).toEqual([]);
    expect(pickedCurrencies("{oops")).toEqual(DEFAULT_PICKED);
    expect(pickedCurrencies('["usd", 1]')).toEqual(DEFAULT_PICKED);
  });
  it("adds and takes away a currency", () => {
    expect(togglePicked(["USD"], "EUR")).toEqual(["USD", "EUR"]);
    expect(togglePicked(["USD", "EUR"], "USD")).toEqual(["EUR"]);
  });
});
