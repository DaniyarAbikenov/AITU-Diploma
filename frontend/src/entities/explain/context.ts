import { createContext, useContext } from "react";

/** Opens the page of a number. Only the working mode provides it: in the demo a number has no server trace. */
export const ExplainContext = createContext<((id: string, ref?: string | null) => void) | null>(
  null,
);
export const useOpenExplain = () => useContext(ExplainContext);
