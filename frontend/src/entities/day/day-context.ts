import { createContext, useContext } from "react";

/** The day whose operations are shown; null where no navigator provides it. */
export type Day = { date: string | null; open: (date: string | null) => void };
export const DayContext = createContext<Day | null>(null);
/** Opens the operations of a date; undefined where nothing can show them. */
export const useOpenDay = () => useContext(DayContext)?.open;
