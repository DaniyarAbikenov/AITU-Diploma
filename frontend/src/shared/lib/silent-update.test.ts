import { afterEach, describe, expect, it } from "vitest";
import {
  _resetSilentUpdateForTest,
  beginWrite,
  endWrite,
  noteTyping,
  readMoment,
  safeMoment,
  screenChanged,
  screenKey,
} from "./silent-update";

afterEach(() => {
  document.body.innerHTML = "";
  _resetSilentUpdateForTest();
});

describe("safe moment for a new version", () => {
  it("is safe only with no dialog, no field in use, nothing typed and no save on its way", () => {
    const calm = { dialogOpen: false, editing: false, typed: false, writing: false };
    expect(safeMoment(calm)).toBe(true);
    for (const k of Object.keys(calm) as Array<keyof typeof calm>)
      expect(safeMoment({ ...calm, [k]: true })).toBe(false);
  });
  it("reads open dialogs and bottom sheets", () => {
    document.body.innerHTML = '<div role="alertdialog"></div>';
    expect(readMoment().dialogOpen).toBe(true);
    document.body.innerHTML = '<div aria-modal="true"></div>';
    expect(readMoment().dialogOpen).toBe(true);
  });
  it("counts a text field in use, not a focused button", () => {
    document.body.innerHTML = '<button id="b">ok</button><textarea id="t"></textarea>';
    (document.getElementById("b") as HTMLElement).focus();
    expect(readMoment().editing).toBe(false);
    (document.getElementById("t") as HTMLElement).focus();
    expect(readMoment().editing).toBe(true);
  });
  it("forgets typing on another screen and counts saves until each is done", () => {
    noteTyping();
    expect(readMoment().typed).toBe(true);
    screenChanged();
    expect(readMoment().typed).toBe(false);
    beginWrite();
    beginWrite();
    endWrite();
    expect(readMoment().writing).toBe(true);
    endWrite();
    endWrite();
    expect(readMoment().writing).toBe(false);
  });
  it("a screen is the page and its view; filters and search stay on the same screen", () => {
    expect(screenKey("/navigator?tab=transactions&q=ко")).toBe(
      screenKey("/navigator?tab=transactions&month=2026-11"),
    );
    expect(screenKey("/navigator?tab=transactions")).not.toBe(screenKey("/navigator?tab=plan"));
    expect(screenKey("/navigator?tab=profile&section=general")).not.toBe(
      screenKey("/navigator?tab=profile&section=security"),
    );
    expect(screenKey("/navigator")).not.toBe(screenKey("/admin"));
  });
});
