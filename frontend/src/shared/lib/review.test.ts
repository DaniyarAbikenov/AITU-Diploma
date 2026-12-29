import { describe, expect, it } from "vitest";
import { groupByMerchant, hintText, reviewReasonText } from "./review";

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

  it("names the source of a hint from the seller base and does not claim people", () => {
    const h = hintText(
      { needsReview: true, hint: { categoryId: "food", share: null, basis: "base" } },
      nameOf,
    );
    expect(h?.label).toBe("Возможно, это: Продукты");
    expect(h?.tip).toContain("OpenStreetMap");
    expect(h?.tip).not.toContain("%");
  });

  it("is empty without a hint or out of the queue", () => {
    expect(hintText({ needsReview: true, hint: null }, nameOf)).toBeNull();
    expect(
      hintText({ needsReview: false, hint: { categoryId: "food", share: 1 } }, nameOf),
    ).toBeNull();
  });
});

describe("groupByMerchant", () => {
  it("puts the most frequent payment first, equal ones by name, and keeps the order inside", () => {
    const rows = [
      { id: 1, merchant: "Яндекс" },
      { id: 2, merchant: "Бакка" },
      { id: 3, merchant: "Аптека" },
      { id: 4, merchant: "Аптека" },
    ];
    expect(groupByMerchant(rows).map((g) => [g.name, g.rows.map((x) => x.id)])).toEqual([
      ["Аптека", [3, 4]],
      ["Бакка", [2]],
      ["Яндекс", [1]],
    ]);
  });
});
