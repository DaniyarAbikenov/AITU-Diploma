import { QueryCache, QueryClient } from "@tanstack/react-query";
import { ApiError } from "@/api/client";

/** What was loaded stays on the screen until the page is reloaded, with or without a connection. */
export function createQueryClient() {
  return new QueryClient({
    queryCache: new QueryCache({
      // a refresh that did not reach the server is not an error of a screen that already has data;
      // any answer of the server (401, 403, 500…) is left as it is
      onError: (error, query) => {
        if (error instanceof ApiError && error.unreachable && query.state.data !== undefined)
          query.setState({ status: "success", error: null });
      },
    }),
    defaultOptions: {
      queries: { gcTime: Infinity },
      // a save without a connection fails at once and keeps the form, instead of being sent later on its own
      mutations: { networkMode: "always" },
    },
  });
}
