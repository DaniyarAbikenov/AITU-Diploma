import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { Companion } from "./Companion";
import { reactionForSync } from "@/features/path-sync/usePathSync";
import type { PathSync } from "@/shared/api/types";

const svg = (props: Parameters<typeof Companion>[0]) =>
  render(<Companion {...props} />).container.querySelector("svg")!;

describe("Companion", () => {
  it("is decorative, light and takes its colours from the tokens", () => {
    const el = svg({});
    expect(el.getAttribute("aria-hidden")).toBe("true");
    expect(el.outerHTML.length).toBeLessThan(6000);
    expect(el.outerHTML).not.toMatch(/#[0-9a-f]{3,8}\b|rgb\(/i);
  });
  it("has three moods that differ in the face", () => {
    const faces = (["neutral", "happy", "support"] as const).map((mood) => {
      const el = svg({ mood });
      expect(el.getAttribute("class")).toContain(mood);
      return el.innerHTML;
    });
    expect(new Set(faces).size).toBe(3);
  });
  it("moves only when asked to, and the stylesheet stills it under reduced motion", () => {
    expect(svg({}).getAttribute("class")).not.toContain("alive");
    expect(svg({ animated: true }).getAttribute("class")).toContain("alive");
    const css = readFileSync("src/shared/styles/screens.css", "utf8");
    expect(css).toMatch(/prefers-reduced-motion: reduce\) \{\s*\.navigator \.nv-companion\.alive/);
  });
});

const sync = (over: Partial<PathSync>): PathSync => ({
  xp: 15,
  level: 1,
  levelXp: 15,
  levelSize: 50,
  current: "plan",
  stations: [],
  companionHidden: false,
  model: "path-1",
  new: [],
  newActions: [],
  today: [],
  todayXp: 0,
  capXp: 10,
  yesterday: [],
  levelUp: false,
  ...over,
});

describe("what the companion says about passed stations", () => {
  it("is silent when nothing was passed", () => {
    expect(reactionForSync(sync({}))).toBeNull();
  });
  it("names one station, several together, and a new level", () => {
    expect(reactionForSync(sync({ new: [{ id: "accounts", label: "Счета", xp: 15 }] }))).toEqual({
      kind: "quest",
      title: "Станция пройдена",
      text: "Счета · +15 XP",
    });
    const two = [
      { id: "accounts", label: "Счета", xp: 15 },
      { id: "plan", label: "Первый план", xp: 25 },
    ];
    expect(reactionForSync(sync({ new: two }))?.title).toBe("Станций пройдено: 2");
    expect(reactionForSync(sync({ new: two, level: 2, levelUp: true }))).toMatchObject({
      kind: "level",
      title: "Новый уровень: 2",
      text: "+40 XP",
    });
  });
});
