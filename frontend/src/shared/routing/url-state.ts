import { useCallback, useEffect, useReducer, useState } from "react";
import {
  anchorId,
  backTab,
  isAnchor,
  parentAnchor,
  returnAddress,
  safeBack,
} from "@/shared/lib/nav-target";
import { PLAN_VIEWS, tabs, type DatesView, type Tab } from "@/shared/model/model";

export { parseTarget } from "@/shared/lib/nav-target";

/**
 * The open view lives in the address: /navigator?tab=dates&view=grid. A reload, the back button and a pasted link
 * all land on the same screen. Old addresses keep working: ?tab=plan opens the first plan view, ?tab=calendar the
 * grid of "Dates".
 *
 * Exact addresses: ?focus=<anchor> scrolls to one block of the view (lib/nav-target.ts lists them) and
 * ?back=<address> brings a flow (the statement import) back to the screen it was started from.
 */
const isTab = (v: string | null): v is Tab => tabs.some((t) => t.id === v);

const params = () =>
  new URLSearchParams(typeof window === "undefined" ? "" : window.location.search);

/**
 * Blocks that used to live in the profile and now belong to other views. An old address names one of them by
 * ?section= or by the anchor (#needs); it opens the new place, scrolled to that block. Currency and accounts stayed
 * in the profile.
 */
const MOVED_FROM_PROFILE: Record<string, { tab: Tab; focus: string }> = {
  basis: { tab: "payments", focus: "basis" },
  needs: { tab: "payments", focus: "needs" },
  rules: { tab: "payments", focus: "payout" },
  payout: { tab: "payments", focus: "payout" },
  history: { tab: "transactions", focus: "operations" },
  categories: { tab: "transactions", focus: "categories" },
};

/**
 * Views of the plan that were folded into others (SoT-018, 2026-12-10): debts live in «Платежи и доходы», the cushion,
 * the scenarios and the decision tree became «Прогноз и решения» with «Сравнить два варианта», the rate is a widget.
 */
const FOLDED: Record<string, { tab: Tab; focus: string | null }> = {
  debts: { tab: "payments", focus: "loans" },
  reserve: { tab: "forecast", focus: null },
  scenarios: { tab: "forecast", focus: "ideas" },
  tree: { tab: "forecast", focus: "ideas" },
  macro: { tab: "forecast", focus: null },
};

function movedEntry() {
  if (typeof window === "undefined") return null;
  const tab = params().get("tab");
  if (tab && FOLDED[tab]) return FOLDED[tab];
  if (tab !== "profile") return null;
  const key = params().get("section") ?? window.location.hash.replace("#", "");
  return MOVED_FROM_PROFILE[key] ?? null;
}

/** The new view for an old profile address, or null when the address still points at the profile. */
export function movedFromProfile(): Tab | null {
  return movedEntry()?.tab ?? null;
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
export const OPERATION_PARAMS = [
  "month",
  "bank",
  "account",
  "kind",
  "category",
  "subcategory",
  "q",
  "review",
  "op",
] as const;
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
export function useOnceParam(key: string): string | null {
  const [asked] = useState(() => params().get(key));
  useEffect(() => {
    if (params().has(key)) writeUrl({ [key]: null }, "replace");
  }, [key]);
  return asked;
}

/** Moves to another view in place of the one in the address, so the back button does not return to a closed one. */
export function replaceTab(tab: Tab) {
  writeUrl({ tab, view: null, focus: null, section: null, ...noOperationParams }, "replace");
  window.dispatchEvent(new PopStateEvent("popstate"));
}

/** Changes the query without touching the other parameters; a null value removes it. */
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
    ? { id, ref: /^[A-Za-z0-9_-]{1,40}$/.test(p.get("ref") ?? "") ? p.get("ref") : null }
    : null;
}

/** The address that opens the page of a number (a real link: it can be copied and opened in a new tab). */
export function explainHref(id: string, ref?: string | null) {
  const p = params(); // keeps the other parameters
  p.delete("view");
  p.delete("focus");
  p.delete("back");
  p.delete("sub");
  p.set("tab", "explain");
  p.set("n", id);
  if (ref) p.set("ref", ref);
  else p.delete("ref");
  return `${window.location.pathname}?${p.toString()}`;
}

/**
 * The address of the screen that is open now, for ?back=: a flow started here comes back here, to the block the
 * button stands in.
 */
export function hereAddress(focus?: string | null): string {
  if (typeof window === "undefined") return "/navigator";
  return returnAddress(window.location.pathname, window.location.search, focus);
}

/** Opens an address of the navigator as a new history entry; the open view follows it like after «Назад». */
export function openAddress(address: string) {
  if (typeof window === "undefined") return;
  window.history.pushState(window.history.state, "", address);
  window.dispatchEvent(new PopStateEvent("popstate", { state: window.history.state }));
  // without a block to land on, the screen opens from its top, as after a click in the menu
  if (!new URLSearchParams(address.split("?")[1] ?? "").has("focus")) window.scrollTo?.({ top: 0 });
}

/**
 * The open view, kept in step with ?tab= in both directions (links, reload, back and forward). `extra` adds other
 * parameters of that view (n and ref of the explain page, section of the profile, filters of operations, focus,
 * back); they are dropped when another view opens.
 */
export function useUrlTab(): [Tab, (t: Tab, extra?: Record<string, string | null>) => void] {
  const [tab, setTab] = useState<Tab>(tabFromUrl);
  const [, bump] = useReducer((n: number) => n + 1, 0); // the same view with other parameters is a new screen
  useEffect(() => {
    // an old address is rewritten to the current one without adding a history entry
    const raw = params().get("tab");
    const moved = movedEntry();
    if (moved) {
      writeUrl({ tab: moved.tab, section: null, focus: moved.focus }, "replace");
      window.history.replaceState(
        window.history.state,
        "",
        window.location.pathname + window.location.search,
      );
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
        sub: null, // the «Что внутри» window of a category
        loan: null, // the open loan window
        focus: null,
        back: null,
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

/**
 * The router resets the scroll to the top once it has rendered a new address, which can happen after our own scroll
 * (and the content above the block may still grow while data loads). So the block is looked at again a few times,
 * and scrolled to again if it was pushed away, until the person scrolls by hand.
 */
function keepInView(el: HTMLElement, scrollTo: () => void) {
  const off = () => Math.abs(el.getBoundingClientRect().top - margin) > 24;
  let byHand = false;
  const stop = () => (byHand = true);
  const events = ["wheel", "touchstart", "keydown", "pointerdown"] as const;
  for (const e of events) window.addEventListener(e, stop, { once: true, passive: true });
  const margin = parseFloat(getComputedStyle(el).scrollMarginTop) || 0;
  // a smooth scroll that is still on its way is left alone; one that was cancelled (the page stands still while the
  // block is elsewhere) is done again at once
  for (const ms of [150, 450, 900]) {
    setTimeout(() => {
      if (byHand || !el.isConnected || !off()) return;
      const y = window.scrollY;
      setTimeout(() => {
        if (!byHand && el.isConnected && window.scrollY === y && off()) scrollTo();
      }, 60);
    }, ms);
  }
  setTimeout(() => {
    for (const e of events) window.removeEventListener(e, stop);
  }, 1000);
}

/** How long a block named by ?focus= may take to appear (the data of the view is still loading). */
const FOCUS_WAIT_MS = 5000;
/** How long a single row may take before the list it belongs to is shown instead. */
const FOCUS_ROW_WAIT_MS = 2500;

/**
 * Scrolls to the block named by ?focus= once it is on the screen: opens the folded <details> around it, marks it
 * for a moment and moves the keyboard focus there. Then ?focus= is dropped (replace), so scrolling by hand and a
 * reload are not pulled back. Runs on arrival and on every change of the address.
 */
export function useFocusTarget() {
  const [, bump] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    window.addEventListener("popstate", bump);
    return () => window.removeEventListener("popstate", bump);
  }, []);
  const focus = params().get("focus");
  const search = typeof window === "undefined" ? "" : window.location.search;
  useEffect(() => {
    if (!isAnchor(focus)) {
      if (focus !== null) writeUrl({ focus: null }, "replace");
      return;
    }
    let done = false;
    const parent = parentAnchor(focus);
    // lands on the block `name` if it is on the screen; reports whether it is there
    const landOn = (name: string) => {
      const el = document.getElementById(anchorId(name));
      if (!el || done) return !!el;
      done = true;
      for (let d = el.parentElement?.closest("details"); d; d = d.parentElement?.closest("details"))
        d.open = true;
      if (el instanceof HTMLDetailsElement) el.open = true;
      const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView?.({ behavior: reduce ? "auto" : "smooth", block: "start" });
      keepInView(el, () => el.scrollIntoView?.({ behavior: "auto", block: "start" }));
      if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
      el.focus({ preventScroll: true });
      el.classList.add("nv-focused");
      setTimeout(() => el.classList.remove("nv-focused"), 2600);
      writeUrl({ focus: null }, "replace");
      return true;
    };
    const land = () => landOn(focus);
    if (land()) return;
    const watch = new MutationObserver(() => {
      if (land()) watch.disconnect();
    });
    watch.observe(document.body, { childList: true, subtree: true });
    // a row that never comes (deleted object, hidden by a filter): land on the list it belongs to
    const fallback = parent
      ? setTimeout(() => {
          if (!done && landOn(parent)) watch.disconnect();
        }, FOCUS_ROW_WAIT_MS)
      : undefined;
    const timer = setTimeout(() => {
      watch.disconnect();
      if (!done) writeUrl({ focus: null }, "replace");
    }, FOCUS_WAIT_MS);
    return () => {
      watch.disconnect();
      clearTimeout(timer);
      if (fallback) clearTimeout(fallback);
    };
  }, [focus, search]);
}

/**
 * The way back of a flow started elsewhere (?back=): where it returns, which view that is, and the return itself.
 * Without ?back= (the menu, a shortcut of the installed app) there is nowhere to return and the flow stays put.
 */
export function useReturn(): { back: string | null; backTab: Tab | null; goBack: () => void } {
  const [, bump] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    window.addEventListener("popstate", bump);
    return () => window.removeEventListener("popstate", bump);
  }, []);
  const back = safeBack(params().get("back"));
  const goBack = useCallback(() => {
    const to = safeBack(params().get("back"));
    if (to) openAddress(to);
  }, []);
  const tab = back ? backTab(back) : null;
  return { back, backTab: back ? (isTab(tab) ? tab : "home") : null, goBack };
}
