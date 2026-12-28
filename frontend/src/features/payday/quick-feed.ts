import type { QueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";
import type { Feed, FeedAction, FeedMessage } from "@/shared/api/types";
import { applyFeed, restoreFeed } from "@/shared/lib/optimistic-read";

/**
 * «Read», «later» and «dismiss» of the savings stream: the cache changes on the click, the requests go in parallel,
 * and a message the server refused comes back as it was. Resolves to the first error, or null.
 * The answers are not written to the cache: they are the lists the stream already shows (and are slow to build).
 */
export async function quickFeed(
  qc: QueryClient,
  messages: FeedMessage[],
  action: FeedAction,
): Promise<Error | null> {
  if (messages.length === 0) return null;
  void qc.cancelQueries({ queryKey: ["feed"] }); // a refetch in flight must not bring the old list back
  qc.setQueryData<Feed>(["feed"], (d) =>
    d ? messages.reduce((acc, m) => applyFeed(acc, m.id, action), d) : d,
  );
  const done = await Promise.allSettled(messages.map((m) => api.feedAction(m.id, action)));
  const failed = done.flatMap((r, i) => (r.status === "rejected" ? [i] : []));
  if (failed.length === 0) return null;
  qc.setQueryData<Feed>(["feed"], (d) =>
    d
      ? restoreFeed(
          d,
          failed.map((i) => messages[i]),
        )
      : d,
  );
  const first = done[failed[0]] as PromiseRejectedResult;
  return first.reason instanceof Error ? first.reason : new Error(String(first.reason));
}
