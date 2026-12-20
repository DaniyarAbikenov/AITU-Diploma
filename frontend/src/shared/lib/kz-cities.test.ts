import { describe, expect, it } from "vitest";
import { KZ_CITIES, QUICK_CITIES, findCity, searchCities } from "./kz-cities";

const names = (q: string) => searchCities(q).map((c) => c.name);

describe("list of cities", () => {
  it("has every city once, with a region and a status", () => {
    expect(KZ_CITIES.length).toBe(89);
    expect(new Set(KZ_CITIES.map((c) => c.name)).size).toBe(KZ_CITIES.length);
    for (const c of KZ_CITIES) {
      expect(c.region, c.name).not.toBe("");
      expect(c.status).toBeGreaterThanOrEqual(1);
      expect(c.status).toBeLessThanOrEqual(5);
    }
  });
  it("has the three republican cities and every quick city", () => {
    expect(
      KZ_CITIES.filter((c) => c.status === 1)
        .map((c) => c.name)
        .sort(),
    ).toEqual(["Алматы", "Астана", "Шымкент"]);
    for (const q of QUICK_CITIES) expect(findCity(q), q).toBeDefined();
  });
  it("uses the regions after the 2022 reform", () => {
    expect(findCity("Семей")?.region).toBe("область Абай");
    expect(findCity("Талдыкорган")?.region).toBe("область Жетісу");
    expect(findCity("Жезказган")?.region).toBe("область Ұлытау");
  });
});

describe("search", () => {
  it("finds by substring, ignoring case", () => {
    expect(names("кокш")).toContain("Кокшетау");
    expect(names("ТАУ")).toEqual(expect.arrayContaining(["Актау", "Кокшетау"]));
  });
  it("treats ё and е alike", () => {
    expect(names("приозерск")).toEqual(["Приозёрск"]);
    expect(names("Приозёрск")).toEqual(["Приозёрск"]);
  });
  it("finds by Kazakh names and letters", () => {
    expect(names("Қостанай")).toEqual(["Костанай"]);
    expect(names("өскемен")).toEqual(["Усть-Каменогорск"]);
    expect(names("орал")).toContain("Уральск");
    expect(names("Қарағанды")).toContain("Караганда");
  });
  it("finds by Latin letters", () => {
    expect(names("almaty")[0]).toBe("Алматы");
    expect(names("Shymkent")).toEqual(["Шымкент"]);
    expect(names("qostanay")).toContain("Костанай");
    expect(names("karaganda")).toContain("Караганда");
    expect(names("oskemen")).toEqual(["Усть-Каменогорск"]);
  });
  it("ignores spaces and hyphens", () => {
    expect(names("усть каменогорск")).toEqual(["Усть-Каменогорск"]);
    expect(names("форт шевченко")).toEqual(["Форт-Шевченко"]);
  });
  it("puts names that start with the query first, then bigger cities", () => {
    const r = names("ал");
    expect(r[0]).toBe("Алматы");
    expect(r.indexOf("Алга")).toBeLessThan(r.indexOf("Шалкар"));
  });
  it("gives nothing for an empty, blank or unknown query", () => {
    expect(names("")).toEqual([]);
    expect(names("   ")).toEqual([]);
    expect(names("Нью-Йорк")).toEqual([]);
    expect(names("zzz")).toEqual([]);
  });
});

describe("findCity", () => {
  it("matches loosely and returns nothing for a stranger", () => {
    expect(findCity("  алматы")?.name).toBe("Алматы");
    expect(findCity("Қонаев")?.name).toBe("Конаев");
    expect(findCity("Москва")).toBeUndefined();
    expect(findCity(null)).toBeUndefined();
  });
});
