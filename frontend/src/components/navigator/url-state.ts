import { useCallback, useEffect, useReducer, useState } from "react";
import { PLAN_VIEWS, tabs, type DatesView, type Tab } from "./model";

/**
 * The open view lives in the address: /navigator?tab=dates&view=grid. A reload, the back button and a pasted link
 * all land on the same screen. Old addresses keep working: ?tab=plan opens the first plan view, ?tab=calendar the
 * grid of "Dates".
 */
const isTab = (v: string | null): v is Tab => tabs.some((t) => t.id === v);

const params = () =>
  new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);

/**
 * Blocks that used to live in the profile and now belong to other views. An old address names one of them by
 * ?section= or by the anchor (#needs); it opens the new place. Currency and accounts stayed in the profile.
 */
const MOVED_FROM_PROFILE: Record<string, Tab> = {
  basis: "payments",
  needs: "payments",
  rules: "payments",
  payout: "payments",
  history: "transactions",
  categories: "transactions",
};

/** The new view for an old profile address, or null when the address still points at the profile. */
export function movedFromProfile(): Tab | null {
  if (typeof window === "undefined" || params().get("tab") !== "profile") return null;
  const key = params().get("section") ?? window.location.hash.replace("#", "");
  return MOVED_FROM_PROFILE[key] ?? null;
}

/** The view named by ?tab= (old values included), otherwise the overview. */
export function tabFromUrl(): Tab {
  const moved = movedFromProfile();
  if (moved) return moved;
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

/** Filters and the open item of the operations screen: they belong to that screen and are dropped with it. */
export const OPERATION_PARAMS = ["month", "bank", "account", "kind", "q", "review", "op"] as const;
const noOperationParams = Object.fromEntries(OPERATION_PARAMS.map((k) => [k, null])) as Record<
  string,
  null
>;

/**
 * One parameter of the address as state: a filter set from a link (?kind=transfers) is already chosen on arrival, a
 * filter chosen by hand is written back, so a reload, the back button and a copied link keep it. The default value
 * is never written.
 */
export function useUrlParam(key: string, fallback = ""): [string, (v: string) => void] {
  const [, bump] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    window.addEventListener("popstate", bump);
    return () => window.removeEventListener("popstate", bump);
  }, []);
  const set = useCallback(
    (v: string) => {
      writeUrl({ [key]: v && v !== fallback ? v : null }, "replace");
      bump();
    },
    [key, fallback],
  );
  return [params().get(key) ?? fallback, set];
}

/**
 * A one-time action asked by the address, such as ?add=1 from a shortcut of the installed app: read on arrival and
 * dropped from the address at once, so the back button and a reload do not repeat it.
 */
export function useOnceParam(key: string): boolean {
  const [asked] = useState(() => params().get(key) === "1");
  useEffect(() => {
    if (params().has(key)) writeUrl({ [key]: null }, "replace");
  }, [key]);
  return asked;
}

/** "transactions?kind=transfers" (what the server names as the target of a card) -> view and parameters. */
export function parseTarget(target: string): { tab: string; extra: Record<string, string> } {
  const [tab, query = ""] = target.split("?");
  return { tab, extra: Object.fromEntries(new URLSearchParams(query)) };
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

/** The number named by ?tab=explain&n=<number>&ref=<object>: what the «Откуда это число» page shows. */
export function explainFromUrl(): { id: string; ref: string | null } | null {
  const p = params(),
    id = p.get("n");
  return p.get("tab") === "explain" && id && /^[a-z][a-z0-9_]{1,40}$/.test(id)
    ? { id, ref: /^[0-9]{1,18}$/.test(p.get("ref") ?? "") ? p.get("ref") : null }
    : null;
}

/** The address that opens the page of a number (a real link: it can be copied and opened in a new tab). */
export function explainHref(id: string, ref?: string | null) {
  const p = params(); // keeps ?mode=
  p.delete("view");
  p.set("tab", "explain");
  p.set("n", id);
  if (ref) p.set("ref", ref);
  else p.delete("ref");
  return `${window.location.pathname}?${p.toString()}`;
}

/**
 * The open view, kept in step with ?tab= in both directions (links, reload, back and forward). `extra` adds other
 * parameters of that view (n and ref of the explain page); they are dropped when another view opens.
 */
export function useUrlTab(): [Tab, (t: Tab, extra?: Record<string, string | null>) => void] {
  const [tab, setTab] = useState<Tab>(tabFromUrl);
  const [, bump] = useReducer((n: number) => n + 1, 0); // the same view with other parameters is a new screen
  useEffect(() => {
    // an old address is rewritten to the current one without adding a history entry
    const raw = params().get("tab");
    const moved = movedFromProfile();
    if (moved) {
      writeUrl({ tab: moved, section: null }, "replace");
      window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
    } else if (raw === "plan" || raw === "calendar")
      writeUrl(
        { tab: tabFromUrl(), view: raw === "calendar" ? "grid" : params().get("view") },
        "replace",
      );
    const sync = () => {
      setTab(tabFromUrl());
      bump();
    };
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  const go = useCallback((t: Tab, extra: Record<string, string | null> = {}) => {
    setTab(t);
    // the dates layout belongs to its own view only
    writeUrl(
      {
        tab: t,
        view: t === "dates" ? params().get("view") : null,
        n: null,
        ref: null,
        section: null, // the open section of the profile belongs to the profile
        ...noOperationParams,
        ...extra,
      },
      "push",
    );
    bump();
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
