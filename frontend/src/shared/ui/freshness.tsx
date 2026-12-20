import { createContext, useContext } from "react";
import type { Freshness } from "@/shared/lib/data-freshness";

/** Set once by LiveNavigator; outside it (or before data loads) freshness is unknown, which counts as stale. */
export const FreshnessContext = createContext<Freshness>({ stale: true, through: null });
export const useFreshness = () => useContext(FreshnessContext);
