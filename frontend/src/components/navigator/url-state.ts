import { useCallback, useEffect, useState } from "react";
import { PLAN_VIEWS, tabs, type DatesView, type Tab } from "./model";

/**
 * The open view lives in the address: /navigator?tab=dates&view=grid. A reload, the back button and a pasted link
 * all land on the same screen. Old addresses keep working: ?tab=plan opens the first plan view, ?tab=calendar the
 * grid of "Dates".
 */
const isTab = (v: string | null): v is Tab => tabs.some((t) => t.id === v);

const params = () =>
  new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);

/** The view named by ?tab= (old values included), otherwise the overview. */
export function tabFromUrl(): Tab {
  const v = params().get("tab");
  if (v === "plan") return PLAN_VIEWS[0];
  if (v === "calendar") return "dates";
  return isTab(v) ? v : "home";
}

/** The dates layout named by ?view=; the old calendar address asks for the grid. */
export function datesViewFromUrl(): DatesView | null {
  const p = params();
  const v = p.get("view");
  if (v === "feed" || v === "grid") return v;
  return p.get("tab") === "calendar" ? "grid" : null;
}

/** Changes the query without touching the other parameters (mode, ...); a null value removes it. */
export function writeUrl(patch: Record<string, string | null>, how: "push" | "replace") {
  if (typeof window === "undefined") return;
  const p = params();
  for (const [k, v] of Object.entries(patch)) {
    if (v === null) p.delete(k);
    else p.set(k, v);
  }
  const query = p.toString(),
    next = `${window.location.pathname}${query ? `?${query}` : ""}${window.location.hash}`;
  if (next === `${window.location.pathname}${window.location.search}${window.location.hash}`)
    return;
  window.history[how === "push" ? "pushState" : "replaceState"](window.history.state, "", next);
}

/** The open view, kept in step with ?tab= in both directions (links, reload, back and forward). */
export function useUrlTab(): [Tab, (t: Tab) => void] {
  const [tab, setTab] = useState<Tab>(tabFromUrl);
  useEffect(() => {
    // an old address is rewritten to the current one without adding a history entry
    const raw = params().get("tab");
    if (raw === "plan" || raw === "calendar")
      writeUrl(
        { tab: tabFromUrl(), view: raw === "calendar" ? "grid" : params().get("view") },
        "replace",
      );
    const sync = () => setTab(tabFromUrl());
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  const go = useCallback((t: Tab) => {
    setTab(t);
    // the dates layout belongs to its own view only
    writeUrl({ tab: t, view: t === "dates" ? params().get("view") : null }, "push");
  }, []);
  return [tab, go];
}

/** The dates layout (feed or grid), kept in ?view= while the "Dates" view is open. */
export function useUrlDatesView(fallback: () => DatesView): [DatesView, (v: DatesView) => void] {
  const [view, setView] = useState<DatesView>(() => datesViewFromUrl() ?? fallback());
  useEffect(() => {
    const sync = () => setView(datesViewFromUrl() ?? fallback());
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, [fallback]);
  const set = useCallback((v: DatesView) => {
    setView(v);
    writeUrl({ view: v }, "replace");
  }, []);
  return [view, set];
}
