import type { Feed, FeedAction, FeedMessage, Notifications } from "@/shared/api/types";

/**
 * Instant «read» for the notification centre: the screen changes on the click and the server catches up.
 * Pure cache transforms; the requests and the rollback are in the bell and in features/payday/quick-feed.ts.
 */

/** Feed actions that only change the message itself (no money moves), so they can be shown before the answer. */
export const QUICK_FEED_ACTIONS: readonly FeedAction[] = ["read", "later", "dismiss"];

const withUnread = (d: Notifications, items: Notifications["items"]): Notifications => ({
  ...d,
  items,
  unread: items.filter((n) => !n.read).length,
});

/** ids: those to mark read; null marks all. */
export const markRead = (d: Notifications, ids: string[] | null): Notifications =>
  withUnread(
    d,
    d.items.map((n) => (!n.read && (!ids || ids.includes(n.id)) ? { ...n, read: true } : n)),
  );

/** Puts the ids back to unread when the server refused. */
export const markUnread = (d: Notifications, ids: string[]): Notifications =>
  withUnread(
    d,
    d.items.map((n) => (ids.includes(n.id) ? { ...n, read: false } : n)),
  );

const withCount = (d: Feed, items: FeedMessage[]): Feed => ({
  ...d,
  items,
  unread: items.filter((m) => m.status === "unread").length,
});

/** What the server will do to the message: «read» marks it, «later» and «dismiss» take it out of the list. */
export const applyFeed = (d: Feed, id: string, action: FeedAction): Feed =>
  withCount(
    d,
    action === "read"
      ? d.items.map((m) => (m.id === id && m.status === "unread" ? { ...m, status: "read" } : m))
      : d.items.filter((m) => m.id !== id),
  );

/** Brings back the messages as they were before the action (newest first, as the server lists them). */
export const restoreFeed = (d: Feed, before: FeedMessage[]): Feed => {
  const back = new Map(before.map((m) => [m.id, m]));
  const kept = d.items.map((m) => back.get(m.id) ?? m);
  const gone = before.filter((m) => !d.items.some((x) => x.id === m.id));
  return withCount(
    d,
    [...kept, ...gone].sort((a, b) => Number(b.id) - Number(a.id)),
  );
};
