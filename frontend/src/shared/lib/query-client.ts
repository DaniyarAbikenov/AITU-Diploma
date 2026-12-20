import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";
import { ApiError } from "@/shared/api/client";

/** What was loaded stays on the screen until the page is reloaded, with or without a connection. */
export function createQueryClient() {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      // a refresh that did not reach the server is not an error of a screen that already has data;
      // any answer of the server (401, 403, 500…) is left as it is
      onError: (error, query) => {
        if (error instanceof ApiError && error.unreachable && query.state.data !== undefined)
          query.setState({ status: "success", error: null });
      },
    }),
    // the heavy values stay as they are until something changes (api/client.ts, KEPT): any saved change asks for them again
    mutationCache: new MutationCache({
      onSuccess: () => {
        for (const key of [
          "moneyPlan",
          "balance",
          "monthEnd",
          "resilience",
          "insights",
          "smart",
          "obligations",
          "savingsStart",
        ])
          void client.invalidateQueries({ queryKey: [key] });
      },
    }),
    defaultOptions: {
      queries: { gcTime: Infinity },
      // a save without a connection fails at once and keeps the form, instead of being sent later on its own
      mutations: { networkMode: "always" },
    },
  });
  return client;
}
