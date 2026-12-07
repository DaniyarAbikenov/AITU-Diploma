import { describe, expect, it } from "vitest";
import type { ScenarioItem } from "@/api/types";
import { applyFilters, changed, missingTags, NO_FILTERS, norm } from "./filter";

const s = (no: number, title: string, over: Partial<ScenarioItem> = {}): ScenarioItem => ({
  id: `cat-${no}`,
  no,
  title,
  kind: "opportunity",
  categoryNo: 1,
  requires: [],
  conditions: "",
  impact: [],
  impactText: "",
  prevalence: "common",
  prevalenceText: "",
  needsSpecialist: false,
  specialist: [],
  investment: false,
  overlaps: [],
  hasCalc: false,
  ...over,
});
const list = [
  s(1, "Повышение заработной платы", { requires: ["job"], hasCalc: true }),
  s(101, "Подработка в такси", {
    categoryNo: 5,
    requires: ["car"],
    conditions: "Автомобиль, водительские права",
  }),
  s(120, "Крупный ремонт двигателя", { kind: "shock", categoryNo: 5, requires: ["car"] }),
  s(58, "Юридические консультации", {
    needsSpecialist: true,
    specialist: ["legal"],
    requires: ["prof_skills"],
  }),
  s(495, "Ускорение инфляции", { kind: "macro", categoryNo: 28 }),
  s(7, "Ёлочный базар", { conditions: "Свободное время" }),
];
const all = { ...NO_FILTERS, onlyMine: false };
const ids = (f: Partial<typeof all>, have: string[] = []) =>
  applyFilters(list, { ...all, ...f }, new Set(have)).map((x) => x.no);

describe("фильтры каталога сценариев", () => {
  it("shows car scenarios only when the profile has a car", () => {
    expect(ids({ onlyMine: true }, [])).toEqual([495, 7]);
    expect(ids({ onlyMine: true }, ["car"])).toEqual([101, 120, 495, 7]);
    expect(ids({ onlyMine: true }, ["car", "job", "prof_skills"])).toHaveLength(6);
  });
  it("without the profile filter everything is shown", () => {
    expect(ids({})).toHaveLength(6);
  });
  it("filters by type, category, calculation and specialist", () => {
    expect(ids({ kind: "shock" })).toEqual([120]);
    expect(ids({ category: 5 })).toEqual([101, 120]);
    expect(ids({ onlyCalc: true })).toEqual([1]);
    expect(ids({ onlySpecialist: true })).toEqual([58]);
    expect(ids({ kind: "shock", category: 28 })).toEqual([]);
  });
  it("searches the title and the conditions, ignoring case, ё and extra spaces", () => {
    expect(ids({ query: "ТАКСИ" })).toEqual([101]);
    expect(ids({ query: "ремонт   двигателя" })).toEqual([120]);
    expect(ids({ query: "елочный" })).toEqual([7]);
    expect(ids({ query: "водительские" })).toEqual([101]);
    expect(ids({ query: "такси двигатель" })).toEqual([]);
  });
  it("names what a scenario still needs and counts changed filters", () => {
    expect(missingTags(list[1], new Set())).toEqual(["car"]);
    expect(missingTags(list[1], new Set(["car"]))).toEqual([]);
    expect(changed(NO_FILTERS)).toBe(0);
    expect(changed({ ...NO_FILTERS, onlyMine: false, kind: "shock" })).toBe(2);
    expect(norm("  Ёлка  ЁЖ ")).toBe("елка еж");
  });
});
