import { describe, expect, it } from "vitest";
import { groupByCategory, hintText, reviewReasonText } from "./review";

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

describe("hintText", () => {
  it("names the category most people choose and the share", () => {
    const h = hintText({ needsReview: true, hint: { categoryId: "food", share: 0.8 } }, nameOf);
    expect(h?.label).toBe("Чаще всего: Продукты");
    expect(h?.tip).toContain("80 %");
  });

  it("does not claim people for a merchant from the catalogue", () => {
    const h = hintText(
      { needsReview: true, hint: { categoryId: "food", share: null, basis: "catalog" } },
      nameOf,
    );
    expect(h?.label).toBe("Обычно это: Продукты");
    expect(h?.tip).not.toContain("%");
  });

  it("is empty without a hint or out of the queue", () => {
    expect(hintText({ needsReview: true, hint: null }, nameOf)).toBeNull();
    expect(
      hintText({ needsReview: false, hint: { categoryId: "food", share: 1 } }, nameOf),
    ).toBeNull();
  });
});

describe("groupByCategory", () => {
  it("puts the most frequent category first, equal ones by name, and keeps the order inside", () => {
    const rows = [
      { id: 1, categoryId: "health" },
      { id: 2, categoryId: "food" },
      { id: 3, categoryId: "other" },
      { id: 4, categoryId: "other" },
    ];
    const groups = groupByCategory(rows, (id) => (id === "other" ? "Другое" : nameOf(id)));
    expect(groups.map((g) => [g.name, g.rows.map((x) => x.id)])).toEqual([
      ["Другое", [3, 4]],
      ["Здоровье", [1]],
      ["Продукты", [2]],
    ]);
  });
});
