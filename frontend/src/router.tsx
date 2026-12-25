import { createRouter } from "@tanstack/react-router";
import { createIsomorphicFn } from "@tanstack/react-start";
import { getRequestHeader } from "@tanstack/react-start/server";
import { NONCE_HEADER } from "@/shared/lib/csp";
import { createQueryClient } from "@/shared/lib/query-client";
import { routeTree } from "./routeTree.gen";
import { z } from "zod";

// zod checks once whether it may compile validators with new Function; the CSP forbids that (no 'unsafe-eval'), so the
// browser logged a blocked eval on every page. Without the check zod validates the same way, only without compiling.
z.config({ jitless: true });

// on the server only: in the browser the router takes the nonce from the page itself
const cspNonce = createIsomorphicFn().server(() => getRequestHeader(NONCE_HEADER));

export const getRouter = () => {
  const queryClient = createQueryClient();

  const router = createRouter({
    routeTree,
    context: { queryClient },
    ssr: { nonce: cspNonce() },
    scrollRestoration: true,
    // a short cross-fade between screens where the browser can (View Transitions), none with reduced motion
    defaultViewTransition: true,
    defaultPreloadStaleTime: 0,
  });

  return router;
};
