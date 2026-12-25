import { webApp } from "./telegram";

/** A light vibration on the key actions of a phone (Android and others with the Vibration API; iOS ignores it). */
const can = () =>
  typeof navigator !== "undefined" &&
  typeof navigator.vibrate === "function" &&
  !(
    typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
  );

function buzz(pattern: number | number[]) {
  // inside Telegram its own feedback is used (it works on iOS too)
  const tg = webApp()?.HapticFeedback;
  if (tg?.impactOccurred) return tg.impactOccurred(Array.isArray(pattern) ? "medium" : "light");
  if (can()) navigator.vibrate(pattern);
}

/** A touch: switching a section, picking an option. */
export const tap = () => buzz(8);
/** A done action: saved, added. */
export const done = () => buzz([10, 40, 14]);
