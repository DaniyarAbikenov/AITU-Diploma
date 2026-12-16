/**
 * Exact addresses inside the navigator: a view (?tab=), its own parameters (profile section, dates layout, filters
 * of operations) and a place on the screen (?focus=<anchor>, the block a button is about). A flow that leads away
 * from a screen (the statement import) carries ?back=<address> and returns there when it is done.
 *
 * Pure functions only: the hooks that read the address live in components/navigator/url-state.ts.
 */

/** Blocks a button can lead to. The element carries id="nv-<anchor>" (Panel anchor=...). */
export const ANCHORS = [
  // Plan → Payments and incomes
  "incomes",
  "obligations",
  "basis",
  "needs",
  "payout",
  "planned",
  // Profile → Financial parameters
  "accounts",
  "assets",
  "bank-report",
  "insight-settings",
  // Operations
  "import",
  "coverage",
  "imports",
  "operations",
  "review",
  "rules",
  "categories",
  // Overview
  "home-operations",
  "home-goals",
  "strategy",
  // Goals
  "goal-accounts",
  // Plan → Payments and incomes: loans and instalments (they were «Долги»)
  "loans",
  // Plan → Forecast and decisions
  "ideas",
  "challenge",
] as const;
export type Anchor = (typeof ANCHORS)[number];

/** A block that names one object: account-12, goal-4 (an id from the server, digits or a uuid). */
const OBJECT_ANCHOR = /^(account|goal|income|obligation|planned)-[A-Za-z0-9-]{1,40}$/;

export const isAnchor = (v: string | null | undefined): v is string =>
  !!v && ((ANCHORS as readonly string[]).includes(v) || OBJECT_ANCHOR.test(v));

/** The DOM id of a block. */
export const anchorId = (anchor: string) => `nv-${anchor}`;

/** The block of one account in Profile → Financial parameters. */
export const accountAnchor = (id: string | number) => `account-${id}`;

/**
 * «transactions?kind=transfers#review» (what the server names as the target of a card, or a link written in code)
 * → the view and its parameters; the part after # becomes ?focus=.
 */
export function parseTarget(target: string): { tab: string; extra: Record<string, string> } {
  const [path, hash = ""] = target.split("#");
  const [tab, query = ""] = path.split("?");
  const extra = Object.fromEntries(new URLSearchParams(query));
  if (isAnchor(hash)) extra.focus = hash;
  return { tab, extra };
}

/** One-time parameters: they belong to the moment of arrival and never go into a return address. */
export const ONCE_PARAMS = ["focus", "back", "import", "add", "shared", "share_error"] as const;

/**
 * The return address of a flow, if it is safe: an address of this app's navigator, never another site
 * (//evil.example, https://…, javascript:) and not too long.
 */
export function safeBack(raw: string | null | undefined): string | null {
  if (!raw || raw.length > 600) return null;
  if (!/^\/navigator(\?|$)/.test(raw)) return null;
  if (/[\s\\]/.test(raw)) return null;
  return raw;
}

/**
 * The address of the screen that is open now, to come back to: one-time parameters dropped, `focus` set to the
 * block the button stands in (the return lands next to it, not at the top of the page).
 */
export function returnAddress(pathname: string, search: string, focus?: string | null): string {
  const p = new URLSearchParams(search);
  for (const k of ONCE_PARAMS) p.delete(k);
  if (focus && isAnchor(focus)) p.set("focus", focus);
  const q = p.toString();
  return `${pathname}${q ? `?${q}` : ""}`;
}

/** The view a return address opens (for the label «Вернуться: Обзор»). */
export function backTab(back: string): string {
  const q = back.split("?")[1] ?? "";
  return new URLSearchParams(q).get("tab") ?? "home";
}
