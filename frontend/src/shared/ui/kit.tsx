import { Info } from "lucide-react";
import { cn } from "@/shared/lib/utils";
import { formatDate } from "@/shared/lib/format";

/** Every estimate shows its date (product honesty requirement). The model version is not shown to users. */
export function EstimateNote({ asOf }: { asOf: string }) {
  return (
    <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
      <Info className="size-3.5" aria-hidden /> Оценка на {formatDate(asOf, true)}
    </p>
  );
}

export function Loading({
  rows = 3,
  h = 56,
  className,
}: {
  rows?: number;
  h?: number;
  className?: string;
}) {
  return (
    <div
      className={cn("nv-skel-stack", className)}
      aria-busy="true"
      role="status"
      aria-label="Загрузка"
    >
      {Array.from({ length: rows }, (_, i) => (
        <span key={i} className="nv-skel" aria-hidden style={{ height: h }} />
      ))}
    </div>
  );
}
