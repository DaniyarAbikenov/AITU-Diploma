import type { ReactNode } from "react";
import { formatDate } from "@/shared/lib/format";
import { useOpenDay } from "./day-context";

/** A date that opens the operations of its day. Outside a DayProvider it is plain text. */
export function DayButton({
  date,
  children,
  className = "",
  label,
}: {
  date: string;
  children?: ReactNode;
  className?: string;
  /** What a screen reader says instead of the date alone, e.g. the events of the day */
  label?: string;
}) {
  const open = useOpenDay();
  const content = children ?? formatDate(date);
  if (!open) return <span className={className}>{content}</span>;
  return (
    <button
      type="button"
      className={`nv-day ${className}`}
      aria-label={`${formatDate(date, true)}: ${label ?? "операции за день"}`}
      aria-haspopup="dialog"
      onClick={() => open(date)}
    >
      {content}
    </button>
  );
}
