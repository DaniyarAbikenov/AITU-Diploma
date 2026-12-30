import { createContext, useContext } from "react";

/** Opens the page of a number. Without a provider a number stays plain text. */
export const ExplainContext = createContext<((id: string, ref?: string | null) => void) | null>(
  null,
);
export const useOpenExplain = () => useContext(ExplainContext);
