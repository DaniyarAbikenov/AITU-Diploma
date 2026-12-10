import { describe, expect, it } from "vitest";
import { reviewReasonText } from "./review";

const names: Record<string, string> = { food: "Продукты", health: "Здоровье" };
const nameOf = (id: string) => names[id] ?? id;

describe("reviewReasonText", () => {
  it("names the categories that fit an ambiguous operation", () => {
    const text = reviewReasonText(
      { needsReview: true, reviewReason: "ambiguous", reviewCandidates: ["food", "health"] },
      nameOf,
    );
    expect(text).toContain("Продукты, Здоровье");
  });

  it("says nothing fitted when the reason is unknown or missing (old operations)", () => {
    expect(reviewReasonText({ needsReview: true, reviewReason: "unknown" }, nameOf)).toMatch(
      /Другое/,
    );
    expect(reviewReasonText({ needsReview: true }, nameOf)).toMatch(/Другое/);
  });

  it("is empty for an operation out of the queue", () => {
    expect(reviewReasonText({ needsReview: false, reviewReason: "unknown" }, nameOf)).toBeNull();
  });
});
