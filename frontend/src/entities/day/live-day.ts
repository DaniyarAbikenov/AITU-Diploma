import type { DayEvent } from "./DayDialog";
import { monthEvents, type EventData } from "@/entities/plan";

/** What the schedule holds for one date: the same events the feed and the grid show. */
export function liveDayEvents(date: string, data: EventData): DayEvent[] {
  return monthEvents(date.slice(0, 7), data)
    .filter((e) => e.date === date)
    .map(({ key, title, note, amount, positive, cancelId }) => ({
      key,
      title,
      note,
      amount,
      positive,
      cancelId,
    }));
}
