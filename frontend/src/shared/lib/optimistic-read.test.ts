import { describe, expect, it } from "vitest";
import type { Feed, FeedMessage, Notifications } from "@/shared/api/types";
import { applyFeed, markRead, markUnread, restoreFeed } from "./optimistic-read";

const n = (id: string, read: boolean): Notifications["items"][number] => ({
  id,
  kind: "review",
  level: "info",
  date: "2026-12-12",
  target: "transactions",
  read,
  facts: {},
});
const m = (id: string, status: FeedMessage["status"]): FeedMessage => ({
  id,
  kind: "missed",
  level: "info",
  status,
  createdAt: "2026-12-16",
  facts: {},
});
const list: Notifications = { unread: 2, items: [n("a", false), n("b", false), n("c", true)] };
const feed: Feed = {
  enabled: true,
  unread: 2,
  items: [m("9", "unread"), m("7", "unread"), m("3", "acted")],
};

describe("optimistic read", () => {
  it("marks the chosen notifications read and recounts", () => {
    const out = markRead(list, ["a"]);
    expect(out.items.map((x) => x.read)).toEqual([true, false, true]);
    expect(out.unread).toBe(1);
    expect(markRead(list, null).unread).toBe(0);
  });

  it("puts them back on a refusal", () => {
    expect(markUnread(markRead(list, null), ["a", "b"])).toEqual(list);
  });

  it("marks a feed message read, and takes later/dismissed ones out", () => {
    const read = applyFeed(feed, "9", "read");
    expect(read.items[0].status).toBe("read");
    expect(read.unread).toBe(1);
    const gone = applyFeed(feed, "7", "later");
    expect(gone.items.map((x) => x.id)).toEqual(["9", "3"]);
    expect(gone.unread).toBe(1);
  });

  it("restores the messages in their place", () => {
    const after = applyFeed(applyFeed(feed, "7", "dismiss"), "9", "read");
    expect(restoreFeed(after, [feed.items[0], feed.items[1]])).toEqual(feed);
  });
});
