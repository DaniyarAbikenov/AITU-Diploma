/** The effect preference lives under its own key: saved demos are not touched. */
const KEY = "navigator-effects-v1";

export function readAnimations(): boolean {
  try {
    return window.localStorage.getItem(KEY) !== "off";
  } catch {
    return true;
  }
}
export function saveAnimations(on: boolean) {
  try {
    window.localStorage.setItem(KEY, on ? "soft" : "off");
  } catch {
    // a blocked storage only means the choice lasts until the page is closed
  }
}
