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
  "forecast-macro",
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
  // Overview and the other views
  "home-limit",
  "home-reserve",
  "home-next",
  "home-week",
  "home-upcoming",
  "home-indicators",
  "home-insights",
  "goals-list",
  "forecast-summary",
  "forecast-chart",
  "path-stations",
  "savings-start",
  "profile-security",
] as const;
export type Anchor = (typeof ANCHORS)[number];

/** A block that names one object: account-12, goal-4 (an id from the server, digits or a uuid). */
const OBJECT_ANCHOR = /^(account|goal|income|obligation|planned|asset|loan)-[A-Za-z0-9-]{1,40}$/;

export const isAnchor = (v: string | null | undefined): v is string =>
  !!v && ((ANCHORS as readonly string[]).includes(v) || OBJECT_ANCHOR.test(v));

/** The block a missing object anchor falls back to (the row is gone or never drawn: land on its list). */
export const PARENT_ANCHOR: Record<string, string> = {
  account: "accounts",
  goal: "goals-list",
  income: "incomes",
  obligation: "obligations",
  planned: "planned",
  asset: "assets",
  loan: "loans",
};
export const parentAnchor = (anchor: string): string | null => {
  const m = OBJECT_ANCHOR.exec(anchor);
  return m ? (PARENT_ANCHOR[m[1]] ?? null) : null;
};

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

/** The `id` attribute of a block, for elements that are not a <Panel>: `<div {...anchorProps("goal-4")}>`. */
export const anchorProps = (anchor: string) => ({ id: anchorId(anchor) });

/** A row of one object: «goal-4», «obligation-12». */
export const objectAnchor = (
  kind: "account" | "goal" | "income" | "obligation" | "planned" | "asset",
  id: string | number,
) => `${kind}-${id}`;

/**
 * Where the object named by a line of «Откуда это число» lives: the view, its own parameters and the block, so a
 * click lands on the row itself and not on the top of a view.
 */
export function refTarget(
  type: string,
  id: string | null,
): { tab: string; extra: Record<string, string> } {
  switch (type) {
    case "account":
      return {
        tab: "profile",
        extra: { section: "finance", focus: id ? objectAnchor("account", id) : "accounts" },
      };
    case "asset":
      return {
        tab: "profile",
        extra: { section: "finance", focus: id ? objectAnchor("asset", id) : "assets" },
      };
    case "setting":
      return { tab: "profile", extra: { section: "finance", focus: "insight-settings" } };
    case "need":
      return { tab: "payments", extra: { focus: "needs" } };
    case "obligation":
      return {
        tab: "payments",
        extra: { focus: id ? objectAnchor("obligation", id) : "obligations" },
      };
    case "income":
      return { tab: "payments", extra: { focus: id ? objectAnchor("income", id) : "incomes" } };
    case "planned":
      return { tab: "payments", extra: { focus: id ? objectAnchor("planned", id) : "planned" } };
    case "goal":
      return { tab: "goals", extra: { focus: id ? objectAnchor("goal", id) : "goals-list" } };
    default:
      return { tab: "transactions", extra: {} };
  }
}
