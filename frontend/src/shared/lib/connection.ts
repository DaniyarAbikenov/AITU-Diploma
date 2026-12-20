import { useSyncExternalStore } from "react";

/** Whether the last request reached the server. The browser's own offline flag is watched separately:
 * a Wi-Fi without internet still counts as «online» there. */
let lost = false;
const listeners = new Set<() => void>();

export function setConnectionLost(next: boolean) {
  if (next === lost) return;
  lost = next;
  listeners.forEach((l) => l());
}

function subscribe(l: () => void) {
  listeners.add(l);
  window.addEventListener("online", l);
  window.addEventListener("offline", l);
  return () => {
    listeners.delete(l);
    window.removeEventListener("online", l);
    window.removeEventListener("offline", l);
  };
}

export const useConnectionLost = () =>
  useSyncExternalStore(
    subscribe,
    () => lost || !navigator.onLine,
    () => false,
  );
