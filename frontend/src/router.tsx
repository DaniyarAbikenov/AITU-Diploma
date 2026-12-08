import { createRouter } from "@tanstack/react-router";
import { createIsomorphicFn } from "@tanstack/react-start";
import { getRequestHeader } from "@tanstack/react-start/server";
import { NONCE_HEADER } from "./lib/csp";
import { createQueryClient } from "./lib/query-client";
import { routeTree } from "./routeTree.gen";

// on the server only: in the browser the router takes the nonce from the page itself
const cspNonce = createIsomorphicFn().server(() => getRequestHeader(NONCE_HEADER));

export const getRouter = () => {
  const queryClient = createQueryClient();

  const router = createRouter({
    routeTree,
    context: { queryClient },
    ssr: { nonce: cspNonce() },
    scrollRestoration: true,
    defaultPreloadStaleTime: 0,
  });

  return router;
};
